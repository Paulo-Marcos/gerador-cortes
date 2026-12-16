"""Transcrever a live no computador quando a legenda do YouTube não serve (RN-49, D-1286).

A legenda que falta, vem sem fala (RN-47) ou é bloqueada (HTTP 429) deixava a live
parada, com o vídeo no disco. O faster-whisper o transcreve com tempo por palavra,
no formato da legenda, e a régua da RN-47 vale para o resultado.

Leva tempo: medido em 13/12/2026 na máquina da PROD (Core 5 120U, sem GPU), cerca de
metade da duração da live. Por isso a barra diz por que está transcrevendo e que a
primeira vez baixa o modelo.

Cancelar pela Fila para o modelo e encerra a barra da tela (D-1292).
"""

import asyncio
from pathlib import Path

from app.domain.projeto.legenda_com_fala import exigir_fala_do_audio
from app.domain.projeto.transcricao_utils import TranscricaoIndisponivelError
from app.infrastructure import asr_local
from app.services.progresso_do_projeto import CanalDeProgresso
from app.services.transcricao_interrompida import MOTIVO_CANCELADA, registrar_cancelamento

_COMPLETO = 100.0
# A barra anda de ponto em ponto: o modelo avisa a cada fala, centenas numa live.
_PASSO_DA_BARRA = 1.0

_SEM_ASR = (
    "A transcrição no computador não está instalada nesta máquina: rode "
    "bin\\bootstrap.ps1 para instalar o faster-whisper."
)


def pode_transcrever(video_path: str) -> bool:
    """Há vídeo no disco e o faster-whisper está instalado."""
    return Path(video_path).is_file() and asr_local.instalado()


async def transcrever_no_lugar_da_legenda(
    video_path: str, motivo: TranscricaoIndisponivelError, canal: CanalDeProgresso
) -> list[dict]:
    """A transcrição do áudio do vídeo, ou o motivo de não haver nenhuma.

    Sem o vídeo no disco segue o motivo da legenda, como antes; sem o faster-whisper,
    o motivo diz como instalá-lo. A falha do ASR acrescenta a sua causa à da legenda.
    """
    if not Path(video_path).is_file():
        raise motivo
    if not asr_local.instalado():
        raise TranscricaoIndisponivelError(f"{motivo} {_SEM_ASR}") from motivo

    publicar = _publicador(canal, _mensagem_da_barra(motivo))
    publicar(0.0)
    try:
        falas = await asr_local.transcrever_falas(Path(video_path), publicar)
    except asyncio.CancelledError:
        # Sem um estado final, a barra "Transcrevendo" ficava parada na tela.
        canal.put_nowait({"status": "erro", "mensagem": MOTIVO_CANCELADA})
        raise
    except Exception as exc:  # noqa: BLE001 — a falha vira o motivo na tela, como a da legenda
        raise TranscricaoIndisponivelError(
            f"{motivo} A transcrição no computador também falhou: {exc}"
        ) from exc
    return exigir_fala_do_audio(falas)


async def transcrever_na_ingestao(
    projeto_id: str, video_path: str, motivo: TranscricaoIndisponivelError, canal: CanalDeProgresso
) -> list[dict]:
    """O mesmo, com o projeto em `transcrevendo`: cancelada, a live não fica presa nele."""
    try:
        return await transcrever_no_lugar_da_legenda(video_path, motivo, canal)
    except asyncio.CancelledError:
        await registrar_cancelamento(projeto_id)
        raise


def _mensagem_da_barra(motivo: TranscricaoIndisponivelError) -> str:
    return (
        f"{motivo} Transcrevendo o áudio no computador. Na primeira vez, o modelo de "
        "voz (cerca de 460 MB) é baixado antes de começar."
    )


def _publicador(canal: CanalDeProgresso, mensagem: str):
    """Publica o avanço vindo da thread do modelo, no máximo um a cada ponto percentual."""
    loop = asyncio.get_running_loop()
    ultimo = {"progresso": -1.0}

    def publicar(progresso: float) -> None:
        if progresso < _COMPLETO and progresso - ultimo["progresso"] < _PASSO_DA_BARRA:
            return
        ultimo["progresso"] = progresso
        update = {"status": "transcrevendo", "progresso": progresso, "mensagem": mensagem}
        loop.call_soon_threadsafe(canal.put_nowait, update)

    return publicar
