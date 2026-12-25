"""Mede cada vídeo do canal nos primeiros 28 dias dele e guarda a medida (RN-65).

Roda em segundo plano, logo depois da sincronização das estatísticas. Não há relógio
por vídeo: cada rodada pergunta o que já fechou os 28 dias e ainda não foi medido. Por
isso o app desligado no dia certo mede na próxima abertura, e os cortes antigos entram
pela mesma porta. Cada consulta grava ao terminar; interrompida, a rodada seguinte
continua de onde parou.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from datetime import datetime

from app.core.logging import operational_error, operational_info
from app.database import AsyncSessionLocal
from app.domain.compartilhado.plataforma import Plataforma
from app.domain.publicacao.agendamento import instante_do_youtube
from app.domain.publicacao.janela_da_medida import (
    METRICA_COMPARAVEL,
    ConsultaDaMedida,
    VideoPorMedir,
    consultas_da_medida,
    dia_do_relatorio,
    proxima_tentativa,
    quando_foi_ao_ar,
)
from app.domain.publicacao.studio_youtube import id_do_video
from app.infrastructure import youtube_analytics
from app.infrastructure.youtube_analytics import YoutubeAnalyticsError
from app.infrastructure.youtube_medida import ClienteDaMedida, ConsultaRecusada, NumerosDoVideo
from app.models import Corte, MedidaDos28Dias, PublicacaoShort, YoutubeVideoStat
from app.models.medidas import FALHOU, MEDIDO
from app.services import sincronizacao
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

# Teto de consultas de uma rodada: um canal com anos de vídeos se completa em alguns
# dias, sem tomar a cota nem segurar a rede.
CONSULTAS_POR_RODADA = 60

TIMEOUT_DA_RODADA_SEG = 600

# Recusas seguidas, sem nenhuma aceita, dizem que o problema é a consulta, e não o vídeo.
_RECUSAS_ATE_PARAR = 3

_SEM_DADOS = "O YouTube não devolveu os números deste vídeo no período."

# A rodada do login pode cruzar com a diária; juntas, gravariam o mesmo vídeo duas vezes.
_uma_rodada_por_vez = asyncio.Lock()


async def medir_em_fundo(timeout_seg: float = TIMEOUT_DA_RODADA_SEG) -> None:
    """Uma rodada que ninguém espera: a falha vai para o log e a próxima tenta de novo."""
    try:
        async with asyncio.timeout(timeout_seg), _uma_rodada_por_vez:
            await medir_o_que_fechou()
    except TimeoutError:
        operational_error("Medida28Dias", f"A rodada passou de {timeout_seg:g}s; continua depois.")
    except YoutubeAnalyticsError as exc:
        operational_error("Medida28Dias", f"Rodada interrompida: {exc}")
    except Exception as exc:  # noqa: BLE001 — não pode matar o laço da sincronização
        operational_error("Medida28Dias", f"Rodada falhou: {exc}")


async def medir_o_que_fechou(agora: datetime | None = None) -> int:
    """Mede até `CONSULTAS_POR_RODADA` janelas prontas; devolve quantas foram aceitas."""
    agora = agora or datetime.utcnow()
    # O canal foi trocado e o app não reiniciou: o login é de um, o banco é do outro.
    if sincronizacao.canal_no_disco() != sincronizacao.canal_do_processo():
        return 0
    async with AsyncSessionLocal() as db:
        videos = await _videos_por_medir(db, agora)
    # Sem janela que possa ter fechado, nem pergunta ao YouTube.
    if not consultas_da_medida(videos, dia_do_relatorio(agora)):
        return 0

    creds = await asyncio.to_thread(youtube_analytics.carregar_credenciais)
    cliente = await asyncio.to_thread(ClienteDaMedida, creds)
    ultimo_dia = await asyncio.to_thread(cliente.ultimo_dia_completo, dia_do_relatorio(agora))
    if ultimo_dia is None:
        return 0
    return await _medir(cliente, consultas_da_medida(videos, ultimo_dia), agora)


async def _medir(
    cliente: ClienteDaMedida, consultas: list[ConsultaDaMedida], agora: datetime
) -> int:
    aceitas = 0
    recusadas: list[tuple[ConsultaDaMedida, str]] = []
    for consulta in _fila_da_rodada(consultas, agora):
        try:
            numeros = await asyncio.to_thread(cliente.numeros, consulta)
        except ConsultaRecusada as exc:
            recusadas.append((consulta, str(exc)))
            if not aceitas and len(recusadas) >= _RECUSAS_ATE_PARAR:
                break
            continue
        aceitas += 1
        await _gravar(consulta, numeros, agora)

    # Com outra aceita, a recusa é desta consulta e gasta uma tentativa dos vídeos dela.
    # Sem nenhuma, o defeito é nosso ou do YouTube: os vídeos não pagam por ele.
    if aceitas:
        for consulta, motivo in recusadas:
            await _gravar_falhas(consulta, consulta.video_ids, motivo, agora)
    if recusadas:
        operational_error("Medida28Dias", f"{len(recusadas)} consultas recusadas.")
    operational_info("Medida28Dias", f"{aceitas} de {len(consultas)} consultas feitas.")
    return aceitas


def _fila_da_rodada(consultas: list[ConsultaDaMedida], agora: datetime) -> list[ConsultaDaMedida]:
    """As duas janelas mais novas e, depois delas, as outras a partir de um ponto que muda a cada dia.

    Sem mudar o ponto, três recusas no topo parariam toda rodada no mesmo lugar, e os
    vídeos antigos nunca seriam medidos.
    """
    fixas = _RECUSAS_ATE_PARAR - 1
    novas, outras = consultas[:fixas], consultas[fixas:]
    comeco = agora.toordinal() % len(outras) if outras else 0
    return (novas + outras[comeco:] + outras[:comeco])[:CONSULTAS_POR_RODADA]


async def _videos_por_medir(db: AsyncSession, agora: datetime) -> list[VideoPorMedir]:
    """Os vídeos públicos da última sincronização sem medida nem espera em aberto.

    O vídeo apagado some da lista do canal e fica com a data de uma sincronização
    anterior; por isso ele não entra, e não gasta consulta.
    """
    ultima_sync = select(func.max(YoutubeVideoStat.sincronizado_em)).scalar_subquery()
    linhas = await db.execute(
        select(YoutubeVideoStat.video_id, YoutubeVideoStat.publicado_em, Corte.youtube_scheduled_at)
        .outerjoin(Corte, Corte.youtube_video_id == YoutubeVideoStat.video_id)
        .outerjoin(MedidaDos28Dias, MedidaDos28Dias.video_id == YoutubeVideoStat.video_id)
        .where(
            YoutubeVideoStat.publico.is_(True),
            YoutubeVideoStat.sincronizado_em == ultima_sync,
            or_(
                MedidaDos28Dias.video_id.is_(None),
                (MedidaDos28Dias.estado == FALHOU)
                & (MedidaDos28Dias.proxima_tentativa_em <= agora),
            ),
        )
    )
    shorts = await _shorts_agendados(db)
    # Dois cortes podem apontar para o mesmo vídeo; ele é medido uma vez.
    videos: dict[str, VideoPorMedir] = {}
    for video_id, publicado_em, agendado in linhas:
        if publicado_em is None:
            continue
        no_ar_em = quando_foi_ao_ar(
            publicado_em, shorts.get(video_id) or instante_do_youtube(agendado or "")
        )
        anterior = videos.get(video_id)
        if anterior is None or no_ar_em > anterior.no_ar_em:
            videos[video_id] = VideoPorMedir(video_id, no_ar_em)
    return list(videos.values())


async def _shorts_agendados(db: AsyncSession) -> dict[str, datetime]:
    """A data marcada de cada short enviado ao YouTube, pelo id do vídeo."""
    linhas = await db.execute(
        select(PublicacaoShort.url, PublicacaoShort.agendado_para)
        .where(
            PublicacaoShort.plataforma == Plataforma.YOUTUBE_SHORTS.value,
            PublicacaoShort.agendado_para.is_not(None),
        )
        .order_by(PublicacaoShort.agendado_para)
    )
    return {id_do_video(url): agendado for url, agendado in linhas if agendado}


async def _gravar(
    consulta: ConsultaDaMedida, numeros: dict[str, NumerosDoVideo], agora: datetime
) -> None:
    async with AsyncSessionLocal() as db, db.begin():
        stats = await _stats(db, consulta.video_ids)
        for video_id in consulta.video_ids:
            stat = stats[video_id]
            medidos = numeros.get(video_id)
            if medidos is None and stat.views == 0:
                # Nunca teve view: a falta da linha é zero mesmo.
                medidos = NumerosDoVideo(0, 0, 0, 0, 0.0)
            if medidos is None:
                await _registrar_falha(db, consulta, stat, _SEM_DADOS, agora)
                continue
            linha = await _linha(db, consulta, stat)
            linha.estado = MEDIDO
            linha.views = medidos.views
            linha.views_comparaveis = medidos.views_comparaveis
            linha.metrica_comparavel = METRICA_COMPARAVEL
            linha.curtidas = medidos.curtidas
            linha.comentarios = medidos.comentarios
            linha.retencao_media_pct = medidos.retencao_media_pct if medidos.views else None
            linha.medido_em = agora
            linha.proxima_tentativa_em = None
            linha.motivo_da_falha = ""


async def _gravar_falhas(
    consulta: ConsultaDaMedida, video_ids: Iterable[str], motivo: str, agora: datetime
) -> None:
    async with AsyncSessionLocal() as db, db.begin():
        for stat in (await _stats(db, video_ids)).values():
            await _registrar_falha(db, consulta, stat, motivo, agora)


async def _registrar_falha(
    db: AsyncSession,
    consulta: ConsultaDaMedida,
    stat: YoutubeVideoStat,
    motivo: str,
    agora: datetime,
) -> None:
    linha = await _linha(db, consulta, stat)
    linha.estado = FALHOU
    linha.tentativas = (linha.tentativas or 0) + 1
    linha.proxima_tentativa_em = proxima_tentativa(linha.tentativas, agora)
    linha.motivo_da_falha = motivo


async def _linha(
    db: AsyncSession, consulta: ConsultaDaMedida, stat: YoutubeVideoStat
) -> MedidaDos28Dias:
    linha = await db.get(MedidaDos28Dias, stat.video_id)
    if linha is None:
        linha = MedidaDos28Dias(video_id=stat.video_id)
        db.add(linha)
    linha.inicio, linha.fim = consulta.inicio, consulta.fim
    linha.duracao_seg = stat.duracao_seg
    return linha


async def _stats(db: AsyncSession, video_ids: Iterable[str]) -> dict[str, YoutubeVideoStat]:
    linhas = await db.scalars(
        select(YoutubeVideoStat).where(YoutubeVideoStat.video_id.in_(list(video_ids)))
    )
    return {stat.video_id: stat for stat in linhas}
