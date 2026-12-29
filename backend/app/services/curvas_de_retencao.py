"""Busca e lê a curva de retenção de cada vídeo do canal (RN-70).

A busca roda em segundo plano, logo depois da medida de 28 dias e na mesma janela dela.
O YouTube responde um vídeo por consulta, então o histórico entra aos poucos, dos mais
novos aos mais antigos, e cada curva se busca uma vez só.
"""

from __future__ import annotations

import asyncio
import json
from datetime import date, datetime, timedelta

from app.core.logging import operational_error, operational_info
from app.database import AsyncSessionLocal
from app.domain.compartilhado.erros import NaoEncontrado
from app.domain.publicacao import curva_de_retencao as dom
from app.domain.publicacao.frente_ao_canal import DIAS_DA_BASE_ESTENDIDA
from app.domain.publicacao.janela_da_medida import proxima_tentativa
from app.infrastructure import youtube_analytics
from app.infrastructure.youtube_analytics import YoutubeAnalyticsError
from app.infrastructure.youtube_medida import ClienteDaMedida, ConsultaRecusada
from app.models import CurvaDeRetencao, MedidaDos28Dias, YoutubeVideoStat
from app.models.medidas import FALHOU, MEDIDO
from app.services import medida_28_dias, sincronizacao
from app.services.frente_ao_canal import tipo_do_video, tipos_sabidos, video_medido
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

TIMEOUT_DA_RODADA_SEG = 600

_SEM_CURVA = "O YouTube não devolveu a curva deste vídeo."

# A rodada do login pode cruzar com a diária.
_uma_rodada_por_vez = asyncio.Lock()


async def buscar_em_fundo(timeout_seg: float = TIMEOUT_DA_RODADA_SEG) -> None:
    """Uma rodada que ninguém espera: a falha vai para o log e a próxima tenta de novo."""
    try:
        async with asyncio.timeout(timeout_seg), _uma_rodada_por_vez:
            await buscar_as_que_faltam()
    except TimeoutError:
        operational_error("Curvas", f"A rodada passou de {timeout_seg:g}s; continua depois.")
    except YoutubeAnalyticsError as exc:
        operational_error("Curvas", f"Rodada interrompida: {exc}")
    except Exception as exc:  # noqa: BLE001 — não pode matar o laço da sincronização
        operational_error("Curvas", f"Rodada falhou: {exc}")


async def buscar_as_que_faltam(agora: datetime | None = None) -> int:
    """Busca as curvas de uma rodada; devolve quantas o YouTube respondeu."""
    agora = agora or datetime.utcnow()
    # O canal foi trocado e o app não reiniciou: o login é de um, o banco é do outro.
    if sincronizacao.canal_no_disco() != sincronizacao.canal_do_processo():
        return 0
    async with AsyncSessionLocal() as db:
        faltam = await _videos_sem_curva(db, agora)
    if not faltam:
        return 0

    creds = await asyncio.to_thread(youtube_analytics.carregar_credenciais)
    cliente = await asyncio.to_thread(ClienteDaMedida, creds)
    aceitas = 0
    recusadas: list[tuple[str, str]] = []
    fila = list(faltam)
    for _ in range(min(len(fila), medida_28_dias.CONSULTAS_POR_RODADA)):
        # Recusado o primeiro, prova com um da metade antiga, outro a cada dia: se for aceito,
        # o defeito era daquele vídeo, e os recusados não prendem a fila para sempre.
        prova = -1 - agora.toordinal() % ((len(fila) + 1) // 2)
        medida = fila.pop(prova if recusadas and not aceitas else 0)
        try:
            pontos = await asyncio.to_thread(
                cliente.curva, medida.video_id, medida.inicio, medida.fim
            )
        except ConsultaRecusada as exc:
            recusadas.append((medida.video_id, str(exc)))
            if not aceitas and len(recusadas) >= medida_28_dias.RECUSAS_ATE_PARAR:
                break
            continue
        aceitas += 1
        await _gravar(medida.video_id, pontos, agora)

    # Sem nenhuma aceita, o defeito é nosso ou do YouTube: os vídeos não pagam por ele.
    if aceitas:
        for video_id, motivo in recusadas:
            await _gravar(video_id, (), agora, motivo=motivo)
    if recusadas:
        operational_error("Curvas", f"{len(recusadas)} consultas recusadas.")
    operational_info("Curvas", f"{aceitas} de {len(faltam)} curvas buscadas.")
    return aceitas


async def ler(video_id: str) -> dict:
    """A curva do vídeo, o normal do canal e as marcas, ou por que ainda não há leitura."""
    async with AsyncSessionLocal() as db:
        medida = await db.get(MedidaDos28Dias, video_id)
        stat = await db.scalar(
            select(YoutubeVideoStat).where(YoutubeVideoStat.video_id == video_id)
        )
        if medida is None or medida.estado != MEDIDO or stat is None:
            raise NaoEncontrado("Este vídeo ainda não tem a medida de 28 dias.")
        guardada = await db.get(CurvaDeRetencao, video_id)
        sabidos = await tipos_sabidos(db)
        canal = await _curvas_de_antes(db, medida.inicio)

    video = video_medido(medida, tipo_do_video(video_id, medida.duracao_seg, sabidos))
    resposta: dict = {
        "video_id": video_id,
        "titulo": stat.titulo,
        "tipo": video.tipo,
        "duracao_seg": video.duracao_seg,
        "minimo_de_views": dom.MINIMO_DE_VIEWS,
        "estado": _estado(video.views, guardada),
        "tenta_de_novo_em": guardada.proxima_tentativa_em if guardada else None,
        "leitura": None,
    }
    if resposta["estado"] != "pronta" or guardada is None:
        return resposta
    curva = dom.CurvaDoVideo(video, _pontos(guardada))
    normal = dom.curva_normal(
        video,
        [
            dom.CurvaDoVideo(
                video_medido(m, tipo_do_video(m.video_id, m.duracao_seg, sabidos)), _pontos(c)
            )
            for m, c in canal
        ],
    )
    marcas = dom.marcar(curva)
    resposta["leitura"] = {
        "pontos": curva.pontos,
        "normal": normal,
        "abertura": dom.ler_abertura(curva, normal),
        "quedas": marcas.quedas,
        "seguram": marcas.seguram,
    }
    return resposta


def _estado(views: int, guardada: CurvaDeRetencao | None) -> str:
    if not dom.tem_publico_para_ler(views):
        return "pouco_publico"
    if guardada is None:
        return "na_fila"
    return "pronta" if guardada.estado == MEDIDO else "falhou"


def _pontos(curva: CurvaDeRetencao) -> tuple[float, ...]:
    return tuple(json.loads(curva.pontos_json))


async def _videos_sem_curva(db: AsyncSession, agora: datetime) -> list[MedidaDos28Dias]:
    """Os medidos, com público para ler e ainda no ar, dos mais novos aos mais antigos."""
    ultima_sync = select(func.max(YoutubeVideoStat.sincronizado_em)).scalar_subquery()
    linhas = await db.scalars(
        select(MedidaDos28Dias)
        .join(YoutubeVideoStat, YoutubeVideoStat.video_id == MedidaDos28Dias.video_id)
        .outerjoin(CurvaDeRetencao, CurvaDeRetencao.video_id == MedidaDos28Dias.video_id)
        .where(
            MedidaDos28Dias.estado == MEDIDO,
            MedidaDos28Dias.views_comparaveis >= dom.MINIMO_DE_VIEWS,
            YoutubeVideoStat.publico.is_(True),
            YoutubeVideoStat.sincronizado_em == ultima_sync,
            or_(
                CurvaDeRetencao.video_id.is_(None),
                (CurvaDeRetencao.estado == FALHOU)
                & (CurvaDeRetencao.proxima_tentativa_em <= agora),
            ),
        )
        .order_by(MedidaDos28Dias.inicio.desc(), MedidaDos28Dias.video_id)
    )
    return list(linhas)


async def _curvas_de_antes(
    db: AsyncSession, dia: date
) -> list[tuple[MedidaDos28Dias, CurvaDeRetencao]]:
    """As curvas que podem entrar no normal de um vídeo daquele dia."""
    linhas = await db.execute(
        select(MedidaDos28Dias, CurvaDeRetencao)
        .join(CurvaDeRetencao, CurvaDeRetencao.video_id == MedidaDos28Dias.video_id)
        .where(
            CurvaDeRetencao.estado == MEDIDO,
            MedidaDos28Dias.inicio < dia,
            MedidaDos28Dias.inicio >= dia - timedelta(days=DIAS_DA_BASE_ESTENDIDA),
        )
    )
    return [(medida, curva) for medida, curva in linhas]


async def _gravar(
    video_id: str, pontos: tuple[float, ...], agora: datetime, *, motivo: str = _SEM_CURVA
) -> None:
    """Guarda a curva; incompleta, conta uma tentativa e espera a próxima."""
    async with AsyncSessionLocal() as db, db.begin():
        linha = await db.get(CurvaDeRetencao, video_id)
        if linha is None:
            linha = CurvaDeRetencao(video_id=video_id)
            db.add(linha)
        if len(pontos) == dom.PONTOS_DA_CURVA:
            linha.estado = MEDIDO
            linha.pontos_json = json.dumps([round(p, 4) for p in pontos])
            linha.buscada_em = agora
            linha.proxima_tentativa_em = None
            linha.motivo_da_falha = ""
            return
        linha.estado = FALHOU
        linha.tentativas = (linha.tentativas or 0) + 1
        linha.proxima_tentativa_em = proxima_tentativa(linha.tentativas, agora)
        linha.motivo_da_falha = motivo
