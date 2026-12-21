"""Reiniciar a live em erro pelo card, retomando da etapa que falhou (D-1308).

A etapa vem da regra do domínio (`retomada_da_live`). Cada uma reusa o caminho que
o app já tem para ela: o download da ingestão, o "Refazer transcrição" (D-444) e a
análise em segundo plano do "Reanalisar", aditiva, que não apaga corte nenhum
(D-298).
"""

from dataclasses import dataclass

from app.core.channel_paths import resolver_do_projeto
from app.database import AsyncSessionLocal
from app.domain.compartilhado.erros import NaoEncontrado, PedidoInvalido
from app.domain.projeto.retomada_da_live import (
    EtapaDaRetomada,
    escolher_etapa_da_retomada,
    tem_transcricao_gravada,
)
from app.domain.projeto.transcricao_utils import TranscricaoIndisponivelError
from app.models import Projeto, StatusProjeto
from app.services.analise import AnaliseService
from app.services.ciclo_de_vida import mudar_projeto
from app.services.ingestao import IngestaoService
from app.services.refazer_transcricao import refazer_transcricao_da_live
from app.services.tasks import fire_and_forget
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True)
class LiveReiniciada:
    projeto_id: str
    etapa: EtapaDaRetomada
    message: str


async def reiniciar_live(projeto_id: str) -> LiveReiniciada:
    """Tira a live do erro pela etapa que falhou. Só a live em `erro` se reinicia aqui."""
    async with AsyncSessionLocal() as db:
        projeto = await db.get(Projeto, projeto_id)
        if projeto is None:
            raise NaoEncontrado("Projeto não encontrado")
        if projeto.status != StatusProjeto.ERRO:
            raise PedidoInvalido(
                f"Só a live em erro se reinicia por aqui: esta está em '{projeto.status}'."
            )
        etapa = escolher_etapa_da_retomada(
            tem_transcricao=tem_transcricao_gravada(projeto.transcricao_raw),
            tem_video_no_disco=_tem_video_no_disco(projeto),
        )
        if etapa is EtapaDaRetomada.TRANSCREVER:
            message = await _transcrever(projeto, db)
        elif etapa is EtapaDaRetomada.ANALISAR:
            message = await _analisar(projeto, db)
        else:
            message = await _baixar(projeto, db)
    return LiveReiniciada(projeto_id=projeto_id, etapa=etapa, message=message)


def _tem_video_no_disco(projeto: Projeto) -> bool:
    caminho = projeto.arquivo_video_path
    return bool(caminho) and resolver_do_projeto(caminho, projeto.id).exists()


async def _transcrever(projeto: Projeto, db: AsyncSession) -> str:
    # Com a legenda, a live vai a `pronto`; sem ela, a transcrição no computador
    # segue em segundo plano e a tira de `erro` quando termina (RN-02, RN-49).
    try:
        resposta = await refazer_transcricao_da_live(projeto, db)
    except TranscricaoIndisponivelError as motivo:
        raise PedidoInvalido(str(motivo)) from motivo
    return f"Recomecei pela transcrição: {resposta['message']}"


async def _analisar(projeto: Projeto, db: AsyncSession) -> str:
    # Sai do erro antes de disparar: um segundo clique não começa outra análise.
    mudar_projeto(projeto, StatusProjeto.PRONTO, origem="reiniciar-live")
    projeto.erro_msg = ""
    await db.commit()
    fire_and_forget(
        AnaliseService.analisar_transcricao(projeto.id),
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
    await db.commit()
    fire_and_forget(
        IngestaoService.processar_projeto(projeto.id, projeto.youtube_url),
        name=f"reinicio-download-{projeto.id[:8]}",
    )
    return "Recomecei pelo download: a live não tinha o vídeo no disco."
