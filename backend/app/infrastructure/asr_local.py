"""Cliente de ASR local — faster-whisper (D-461, D-1286).

Isola a dependência pesada (faster-whisper + modelo baixado) atrás de funções
async simples, no mesmo arranjo do `diarizacao_client` (D-286). Dois usos:

- `transcrever_palavras`: as palavras do bruto de um short. TOLERANTE A FALHA:
  qualquer erro vira `None` e o chamador cai na auto-legenda do YouTube — nunca
  derruba a geração do short. Ligado por `settings.asr_local_habilitado`.
- `transcrever_falas`: a live inteira, no formato da legenda, quando a legenda do
  YouTube não serve (RN-49). Aqui a falha SOBE: quem chama tem o motivo da legenda
  e junta os dois na tela.

O modelo (`settings.asr_modelo`, `small` = equilíbrio entre grafia e tempo em CPU)
é baixado do HuggingFace na primeira execução, cerca de 460 MB, e fica em cache.

POR QUE ASR local e não a auto-legenda: 85% das visualizações de short são no
mudo, então a legenda é o conteúdo. Erro de grafia do YouTube, que passa
despercebido num texto auxiliar, vira o próprio produto quando está queimado no
vídeo em corpo grande.
"""

from __future__ import annotations

import asyncio
import importlib.util
import logging
import os
import threading
import wave
from collections.abc import Callable, Iterable
from pathlib import Path

import numpy as np
from app.config import settings
from app.infrastructure.ffmpeg_runner import run_ffmpeg_simple

logger = logging.getLogger(__name__)

_AUDIO_DO_SHORT = "asr_audio.wav"
_AUDIO_DA_LIVE = "asr_live.wav"
_TAXA = 16000
_ESCALA_PCM16 = 32768.0
_COMPLETO = 100.0

# Medido em 13/12/2026 na máquina da PROD (Core 5 120U, 12 threads lógicas), 3 min
# de live: o padrão do CTranslate2 levou 0,63 do tempo real; 8 threads, 0,48; 12,
# 0,73 (os núcleos de eficiência atrasam os outros). Sobram núcleos para o app.
_THREADS = min(8, os.cpu_count() or 4)

# Duas lives ao mesmo tempo dividiriam a CPU e dobrariam o tempo das duas.
_UM_POR_VEZ = threading.Lock()


def instalado() -> bool:
    return importlib.util.find_spec("faster_whisper") is not None


async def transcrever_palavras(video_path: Path) -> list[dict] | None:
    """Palavras com tempo do áudio do vídeo, ou `None` quando o ASR não roda.

    `None` não é erro: é o sinal de "use a outra fonte". O chamador decide.
    """
    if not settings.asr_local_habilitado:
        logger.info("[ASR] desligado por configuracao (asr_local_habilitado=false)")
        return None
    if not instalado():
        logger.info("[ASR] faster-whisper nao instalado; usando a auto-legenda como fonte")
        return None

    wav_path: Path | None = None
    try:
        wav_path = await _extrair_audio(video_path, _AUDIO_DO_SHORT)
        falas = await asyncio.to_thread(_transcrever_sync, wav_path, _sem_progresso)
    except Exception as exc:  # noqa: BLE001 — ASR nunca derruba a geracao do short
        logger.warning("[ASR] falhou em %s: %s", video_path.name, exc)
        return None
    finally:
        if wav_path is not None:
            wav_path.unlink(missing_ok=True)
    return [palavra for fala in falas for palavra in fala["palavras"]]


async def transcrever_falas(video_path: Path, ao_avancar: Callable[[float], None]) -> list[dict]:
    """As falas da live com tempo por palavra, no formato da legenda (RN-49).

    `ao_avancar` recebe a porcentagem do áudio já transcrita, de dentro da thread
    do modelo. Levanta a exceção de qualquer falha (ffmpeg, download do modelo,
    inferência).
    """
    wav_path = await _extrair_audio(video_path, _AUDIO_DA_LIVE)
    try:
        return await asyncio.to_thread(_transcrever_sync, wav_path, ao_avancar)
    finally:
        wav_path.unlink(missing_ok=True)


def _sem_progresso(_progresso: float) -> None:
    """O short não mostra barra: o avanço do modelo não tem para onde ir."""


async def _extrair_audio(video_path: Path, nome: str) -> Path:
    """WAV mono 16 kHz — o formato que os modelos de ASR esperam."""
    wav_path = video_path.with_name(nome)
    await run_ffmpeg_simple(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(video_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            str(_TAXA),
            "-c:a",
            "pcm_s16le",
            str(wav_path),
        ]
    )
    return wav_path


def _classe_do_modelo():
    from faster_whisper import WhisperModel  # type: ignore[import-not-found]

    return WhisperModel


def _carregar_audio(wav_path: Path) -> np.ndarray:
    """O WAV como float32 em [-1, 1], que o modelo aceita direto.

    O faster-whisper 1.2.1 abre um caminho com `av.open(metadata_errors=...)`, e o
    PyAV 19 (o do lock em Python 3.12+) não aceita mais esse argumento: TypeError,
    medido em 13/12/2026. Com o áudio já decodificado, o PyAV não é chamado.
    """
    with wave.open(str(wav_path), "rb") as arquivo:
        quadros = arquivo.readframes(arquivo.getnframes())
    return np.frombuffer(quadros, dtype=np.int16).astype(np.float32) / _ESCALA_PCM16


def _transcrever_sync(wav_path: Path, ao_avancar: Callable[[float], None]) -> list[dict]:
    """Roda o modelo (bloqueante, por isso vive numa thread) e devolve as falas."""
    audio = _carregar_audio(wav_path)
    with _UM_POR_VEZ:
        logger.info(
            "[ASR] carregando o modelo '%s' (na primeira vez o faster-whisper o baixa, "
            "cerca de 460 MB)",
            settings.asr_modelo,
        )
        modelo = _classe_do_modelo()(
            settings.asr_modelo, device="auto", compute_type="int8", cpu_threads=_THREADS
        )
        segmentos, info = modelo.transcribe(
            audio,
            language=settings.asr_idioma or None,
            word_timestamps=True,
            vad_filter=True,
        )
        falas = _falas(segmentos, float(info.duration or 0.0), ao_avancar)
    logger.info("[ASR] %d falas transcritas de %s", len(falas), wav_path.name)
    return falas


def _falas(segmentos: Iterable, duracao: float, ao_avancar: Callable[[float], None]) -> list[dict]:
    """Cada segmento do modelo vira uma fala `start`/`end`/`texto`/`palavras`.

    Os segmentos saem de um gerador: é ao consumi-lo que o modelo trabalha, e o
    fim de cada um diz quanto do áudio já foi.
    """
    falas: list[dict] = []
    for segmento in segmentos:
        falas.append(
            {
                "start": float(segmento.start),
                "end": float(segmento.end),
                "texto": str(segmento.text).strip(),
                "palavras": _palavras(segmento),
            }
        )
        if duracao > 0:
            ao_avancar(min(_COMPLETO, _COMPLETO * float(segmento.end) / duracao))
    return falas


def _palavras(segmento) -> list[dict]:
    palavras: list[dict] = []
    for palavra in getattr(segmento, "words", None) or []:
        texto = str(getattr(palavra, "word", "")).strip()
        if texto:
            palavras.append(
                {
                    "texto": texto,
                    "inicio_seg": float(getattr(palavra, "start", 0.0) or 0.0),
                    "fim_seg": float(getattr(palavra, "end", 0.0) or 0.0),
                }
            )
    return palavras
