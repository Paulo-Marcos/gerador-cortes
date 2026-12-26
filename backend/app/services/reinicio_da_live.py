"""Reiniciar a live em erro, retomando da etapa que falhou (D-1308, D-1313).

O "Reiniciar" do card pede uma; o "Reiniciar falhados" da Biblioteca pede todas.

A etapa vem da regra do domínio (`retomada_da_live`). Cada uma reusa o caminho que
o app já tem para ela: o download da ingestão, o "Refazer transcrição" (D-444) e a
cadeia da análise, aditiva, que não apaga corte nenhum (D-298).

De qualquer etapa a live segue sozinha até os trechos (RN-61), mesmo a que é anterior à
regra: reiniciar é o gesto do operador que a pede. A IA que já respondeu não roda de novo.

Uma retomada por live (D-1318): ela continua em `erro` enquanto a legenda baixa, e
sem a marca o card, outra aba ou o botão global a retomariam de novo.
"""

import logging
from collections import Counter
from dataclasses import dataclass

from app.core.channel_paths import resolver_do_projeto
from app.database import AsyncSessionLocal
from app.domain.compartilhado.erros import NaoEncontrado, PedidoInvalido
from app.domain.projeto.retomada_da_live import (
    EtapaDaRetomada,
    escolher_etapa_da_retomada,
    tem_transcricao_com_fala,
)
from app.domain.projeto.transcricao_utils import TranscricaoIndisponivelError
from app.models import Projeto, StatusProjeto
from app.services import cadeia_da_analise, transcricao_em_segundo_plano, video_da_montagem
from app.services.ciclo_de_vida import mudar_projeto
from app.services.ingestao import IngestaoService
from app.services.refazer_transcricao import refazer_transcricao_da_live
from app.services.registro_da_cadeia import retomar_a_cadeia
from app.services.tasks import fire_and_forget
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

# As lives tomadas por um pedido em curso. Vive na memória do único processo que
# atende, como a fila de `transcricao_em_segundo_plano`.
_tomadas: set[str] = set()


@dataclass(frozen=True)
class LiveReiniciada:
    projeto_id: str
    etapa: EtapaDaRetomada
    message: str


class _ForaDoErro(PedidoInvalido):
    """A live não está mais em `erro`: outro caminho já a tirou de lá."""


def _tomar(projeto_id: str) -> bool:
    """Marca a live como deste pedido; False se ela já está sendo retomada.

    Não há espera entre conferir e marcar: dois pedidos não passam juntos. A
    transcrição no computador conta, porque a live segue em `erro` até ela acabar
    (RN-49). Quem toma, solta num `finally`.
    """
    if projeto_id in _tomadas or transcricao_em_segundo_plano.em_curso(projeto_id):
        return False
    _tomadas.add(projeto_id)
    return True


async def reiniciar_live(projeto_id: str) -> LiveReiniciada:
    """Tira a live do erro pela etapa que falhou, uma retomada por vez."""
    if not _tomar(projeto_id):
        raise PedidoInvalido("Esta live já está sendo reiniciada. Aguarde terminar.")
    try:
        return await _retomar(projeto_id)
    finally:
        _tomadas.discard(projeto_id)


async def _retomar(projeto_id: str) -> LiveReiniciada:
    """Só a live em `erro` se reinicia aqui."""
    async with AsyncSessionLocal() as db:
        projeto = await db.get(Projeto, projeto_id)
        if projeto is None:
            raise NaoEncontrado("Projeto não encontrado")
        if projeto.status != StatusProjeto.ERRO:
            raise _ForaDoErro(
                f"Só a live em erro se reinicia por aqui: esta está em '{projeto.status}'."
            )
        if projeto.montagem is not None:
            await video_da_montagem.recomecar(projeto_id)
            return LiveReiniciada(
                projeto_id, EtapaDaRetomada.MONTAR, "Recomecei a montagem do vídeo."
            )
        etapa = escolher_etapa_da_retomada(
            tem_transcricao=tem_transcricao_com_fala(projeto.transcricao_raw),
            tem_video_no_disco=_tem_video_no_disco(projeto),
        )
        if etapa is EtapaDaRetomada.TRANSCREVER:
            message = await _transcrever(projeto, db)
        elif etapa is EtapaDaRetomada.ANALISAR:
            message = await _analisar(projeto, db)
        else:
            message = await _baixar(projeto, db)
    return LiveReiniciada(projeto_id=projeto_id, etapa=etapa, message=message)


@dataclass(frozen=True)
class LivesReiniciadas:
    message: str
    total: int
    ids: list[str]


_PELA_ETAPA = {
    EtapaDaRetomada.BAIXAR: "pelo download",
    EtapaDaRetomada.TRANSCREVER: "pela transcrição",
    EtapaDaRetomada.ANALISAR: "pela análise",
    EtapaDaRetomada.MONTAR: "pela montagem do vídeo",
}


async def reiniciar_falhadas() -> LivesReiniciadas:
    """Reinicia toda live em `erro`, cada uma pela etapa dela. A que não dá para
    retomar fica em erro e entra na frase com o motivo, sem segurar as outras."""
    async with AsyncSessionLocal() as db:
        em_erro = (
            await db.execute(
                select(Projeto.id, Projeto.titulo_live).where(Projeto.status == StatusProjeto.ERRO)
            )
        ).all()

    # Toma todas antes da primeira espera: a que aguarda a vez também já é deste pedido.
    minhas = [(projeto_id, titulo) for projeto_id, titulo in em_erro if _tomar(projeto_id)]
    a_soltar = {projeto_id for projeto_id, _ in minhas}
    em_andamento = len(em_erro) - len(minhas)
    retomadas: list[LiveReiniciada] = []
    falhas: list[str] = []
    try:
        for projeto_id, titulo in minhas:
            try:
                retomadas.append(await _retomar(projeto_id))
            except _ForaDoErro:
                em_andamento += 1
            except Exception as motivo:  # noqa: BLE001 — a falha de uma live não para as outras
                logger.warning("Não retomei a live %s: %s", projeto_id[:8], motivo)
                falhas.append(f"{titulo or projeto_id[:8]}: {motivo}")
            # Cada uma é solta assim que termina: a que falhou já pode ser tentada de novo.
            a_soltar.discard(projeto_id)
            _tomadas.discard(projeto_id)
    finally:
        # Só o que ainda é deste pedido: a já solta pode ter sido tomada por outro.
        _tomadas.difference_update(a_soltar)

    return LivesReiniciadas(
        message=_resumo(retomadas, falhas, em_andamento),
        total=len(retomadas),
        ids=[live.projeto_id for live in retomadas],
    )


def _resumo(retomadas: list[LiveReiniciada], falhas: list[str], em_andamento: int) -> str:
    frases = []
    if retomadas:
        por_etapa = Counter(live.etapa for live in retomadas)
        etapas = ", ".join(
            f"{por_etapa[etapa]} {nome}" for etapa, nome in _PELA_ETAPA.items() if por_etapa[etapa]
        )
        quantas = "1 live" if len(retomadas) == 1 else f"{len(retomadas)} lives"
        frases.append(f"Retomei {quantas} ({etapas}).")
    if em_andamento == 1:
        frases.append("Deixei 1 live que já estava em andamento.")
    elif em_andamento:
        frases.append(f"Deixei {em_andamento} lives que já estavam em andamento.")
    if falhas:
        frases.append(f"Não deu para retomar {len(falhas)}. {' | '.join(falhas)}")
    return " ".join(frases) or "Nenhuma live em erro para reiniciar."


def _tem_video_no_disco(projeto: Projeto) -> bool:
    caminho = projeto.arquivo_video_path
    return bool(caminho) and resolver_do_projeto(caminho, projeto.id).exists()


async def _transcrever(projeto: Projeto, db: AsyncSession) -> str:
    # Com a legenda, a live vai a `pronto`; sem ela, a transcrição no computador
    # segue em segundo plano e a tira de `erro` quando termina (RN-02, RN-49). O pedido
    # da cadeia é gravado antes: quem termina a transcrição, aqui ou lá, já o encontra.
    retomar_a_cadeia(projeto)
    await db.commit()
    try:
        resposta = await refazer_transcricao_da_live(projeto, db)
    except TranscricaoIndisponivelError as motivo:
        raise PedidoInvalido(str(motivo)) from motivo
    return f"Recomecei pela transcrição: {resposta['message']}"


async def _analisar(projeto: Projeto, db: AsyncSession) -> str:
    # Sai do erro antes de disparar: um segundo clique não começa outra análise.
    mudar_projeto(projeto, StatusProjeto.PRONTO, origem="reiniciar-live")
    projeto.erro_msg = ""
    retomar_a_cadeia(projeto)
    await db.commit()
    fire_and_forget(
        cadeia_da_analise.executar(projeto.id),
        name=f"reinicio-analise-{projeto.id[:8]}",
    )
    return "Recomecei pela análise: a transcrição já estava gravada."


async def _baixar(projeto: Projeto, db: AsyncSession) -> str:
    if not projeto.youtube_url:
        raise PedidoInvalido("Esta live não tem o endereço do vídeo para baixar de novo.")
    mudar_projeto(projeto, StatusProjeto.PENDENTE, origem="reiniciar-live")
    projeto.erro_msg = ""
    projeto.arquivo_video_path = ""
    projeto.transcricao_raw = ""
    projeto.progresso_download = 0
    retomar_a_cadeia(projeto)
    await db.commit()
    fire_and_forget(
        IngestaoService.processar_projeto(projeto.id, projeto.youtube_url),
        name=f"reinicio-download-{projeto.id[:8]}",
    )
    return "Recomecei pelo download: a live não tinha o vídeo no disco."
