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

A live vai ao modelo em pedaços (D-1292): inteira, a memória crescia com a duração.
Cancelar quem espera para o modelo na fala seguinte, e a vez fica livre.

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
import uuid
import wave
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager, suppress
from pathlib import Path

from app.config import settings
from app.infrastructure import audio_em_pedacos
from app.infrastructure.ffmpeg_runner import run_ffmpeg_simple
from app.infrastructure.render.ffmpeg_basic import FILTRO_AUDIO_SEM_LACUNAS

logger = logging.getLogger(__name__)

_AUDIO_DO_SHORT = "asr_audio"
_AUDIO_DA_LIVE = "asr_live"
_COMPLETO = 100.0

# Medido em 13/12/2026 na máquina da PROD (Core 5 120U, 12 threads lógicas), 3 min
# de live: o padrão do CTranslate2 levou 0,63 do tempo real; 8 threads, 0,48; 12,
# 0,73 (os núcleos de eficiência atrasam os outros). Sobram núcleos para o app.
_THREADS = min(8, os.cpu_count() or 4)

# Duas lives ao mesmo tempo dividiriam a CPU e dobrariam o tempo das duas.
_UM_POR_VEZ = threading.Lock()
# De quanto em quanto tempo quem espera a vez confere se ainda é para esperar.
_ESPERA_PELA_VEZ_S = 0.5
# O modelo aproveita até 223 tokens do que veio antes e descarta o resto. Medido: cerca
# de 24 tokens por fala.
_FALAS_DE_CONTEXTO = 10


class TranscricaoParada(Exception):
    """Pararam a transcrição: ninguém mais espera o resultado."""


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

    try:
        wav_path = await _extrair_audio(video_path, _nome_unico(_AUDIO_DO_SHORT))
        falas = await _transcrever_em_thread(wav_path, _sem_progresso)
    except Exception as exc:  # noqa: BLE001 — ASR nunca derruba a geracao do short
        logger.warning("[ASR] falhou em %s: %s", video_path.name, exc)
        return None
    return [palavra for fala in falas for palavra in fala["palavras"]]


async def transcrever_falas(video_path: Path, ao_avancar: Callable[[float], None]) -> list[dict]:
    """As falas da live com tempo por palavra, no formato da legenda (RN-49).

    `ao_avancar` recebe a porcentagem do áudio já transcrita, de dentro da thread
    do modelo. Levanta a exceção de qualquer falha (ffmpeg, download do modelo,
    inferência).
    """
    _apagar_sobras(video_path.parent)
    wav_path = await _extrair_audio(video_path, _nome_unico(_AUDIO_DA_LIVE))
    return await _transcrever_em_thread(wav_path, ao_avancar)


def _sem_progresso(_progresso: float) -> None:
    """O short não mostra barra: o avanço do modelo não tem para onde ir."""


def _nome_unico(prefixo: str) -> str:
    """Um nome por transcrição: a cancelada ainda apaga o seu áudio alguns segundos
    depois, e com nome fixo apagaria o de quem recomeçou a mesma live."""
    return f"{prefixo}_{uuid.uuid4().hex[:8]}.wav"


def _apagar_sobras(pasta: Path) -> None:
    """O áudio que um app derrubado no meio deixou (115 MB por hora de live).

    Só há uma transcrição por live; o áudio ainda aberto por uma que está parando
    o Windows não deixa apagar, e ela mesma o apaga.
    """
    for sobra in pasta.glob(f"{_AUDIO_DA_LIVE}*.wav"):
        with suppress(OSError):
            sobra.unlink()


async def _extrair_audio(video_path: Path, nome: str) -> Path:
    """WAV mono 16 kHz — o formato que os modelos de ASR esperam.

    O áudio do bruto tem um buraco curto de carimbo em cada emenda. O WAV não guarda
    carimbo: sem preencher os buracos ele sai mais curto que o vídeo, e a legenda
    adianta mais a cada emenda (medido: 535 ms no fim de um bruto de 20 partes).
    """
    wav_path = video_path.with_name(nome)
    try:
        await run_ffmpeg_simple(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(video_path),
                "-vn",
                "-af",
                FILTRO_AUDIO_SEM_LACUNAS,
                "-ac",
                "1",
                "-ar",
                str(audio_em_pedacos.TAXA),
                "-c:a",
                "pcm_s16le",
                str(wav_path),
            ]
        )
    except BaseException:
        # Falha ou cancelamento: o áudio pela metade não serve a ninguém.
        with suppress(OSError):
            wav_path.unlink()
        raise
    return wav_path


async def _transcrever_em_thread(wav_path: Path, ao_avancar: Callable[[float], None]) -> list[dict]:
    """Roda o modelo numa thread e, se quem espera for cancelado, manda o modelo parar.

    `asyncio.to_thread` não é cancelável: sem o aviso, a thread seguia até o fim da
    live com a vez presa (D-1292). O cancelamento volta na hora; a thread para na fala
    seguinte, apaga o áudio e solta a vez.
    """
    parar = threading.Event()
    try:
        return await asyncio.to_thread(_transcrever_sync, wav_path, ao_avancar, parar)
    except asyncio.CancelledError:
        parar.set()
        raise


def _transcrever_sync(
    wav_path: Path, ao_avancar: Callable[[float], None], parar: threading.Event
) -> list[dict]:
    """Espera a vez, transcreve e apaga o áudio (bloqueante, por isso vive numa thread)."""
    try:
        with _na_vez(parar), wave.open(str(wav_path), "rb") as audio:
            falas = _transcrever_audio(audio, ao_avancar, parar)
    finally:
        wav_path.unlink(missing_ok=True)
    logger.info("[ASR] %d falas transcritas de %s", len(falas), wav_path.name)
    return falas


@contextmanager
def _na_vez(parar: threading.Event) -> Iterator[None]:
    while not _UM_POR_VEZ.acquire(timeout=_ESPERA_PELA_VEZ_S):
        _conferir_parada(parar)
    try:
        _conferir_parada(parar)
        yield
    finally:
        _UM_POR_VEZ.release()


def _conferir_parada(parar: threading.Event) -> None:
    if parar.is_set():
        logger.info("[ASR] transcrição parada a pedido")
        raise TranscricaoParada


def _classe_do_modelo():
    from faster_whisper import WhisperModel  # type: ignore[import-not-found]

    return WhisperModel


def _carregar_modelo():
    logger.info(
        "[ASR] carregando o modelo '%s' (na primeira vez o faster-whisper o baixa, "
        "cerca de 460 MB)",
        settings.asr_modelo,
    )
    return _classe_do_modelo()(
        settings.asr_modelo, device="auto", compute_type="int8", cpu_threads=_THREADS
    )


def _transcrever_audio(
    audio: wave.Wave_read, ao_avancar: Callable[[float], None], parar: threading.Event
) -> list[dict]:
    """As falas de todos os pedaços, com o tempo contado do começo da live.

    Cada pedaço leva o fim do texto do anterior, como o modelo já faz sozinho entre as
    janelas de 30 s de um áudio só.

    O modelo recebe o áudio já decodificado: o faster-whisper 1.2.1 abre um caminho com
    `av.open(metadata_errors=...)`, e o PyAV 19 (o do lock em Python 3.12+) não aceita
    mais esse argumento: TypeError, medido em 13/12/2026.
    """
    modelo = _carregar_modelo()
    total = audio_em_pedacos.duracao_seg(audio)
    idioma = settings.asr_idioma or None
    falas: list[dict] = []
    for pedaco in audio_em_pedacos.em_pedacos(audio):
        _conferir_parada(parar)
        segmentos, info = modelo.transcribe(
            pedaco.amostras,
            language=idioma,
            word_timestamps=True,
            vad_filter=True,
            initial_prompt=_contexto(falas),
        )
        falas += _falas(
            _ate_parar(segmentos, parar),
            float(info.duration),
            _avanco_na_live(pedaco, total, ao_avancar),
            pedaco.inicio_seg,
        )
        # Sem idioma configurado, vale o do primeiro pedaço com fala: num trecho mudo a
        # detecção chuta, e o chute iria para a live inteira.
        if falas:
            idioma = idioma or info.language
    return falas


def _ate_parar(segmentos: Iterable, parar: threading.Event) -> Iterator:
    """Os segmentos saem de um gerador: é ao pedir o próximo que o modelo trabalha."""
    for segmento in segmentos:
        _conferir_parada(parar)
        yield segmento


def _avanco_na_live(
    pedaco: audio_em_pedacos.Pedaco, total_seg: float, ao_avancar: Callable[[float], None]
) -> Callable[[float], None]:
    """Traduz a porcentagem do pedaço na da live inteira, que é a da barra."""

    def avancar(no_pedaco: float) -> None:
        feito_seg = pedaco.inicio_seg + pedaco.duracao_seg * no_pedaco / _COMPLETO
        ao_avancar(min(_COMPLETO, _COMPLETO * feito_seg / total_seg))

    return avancar


def _falas(
    segmentos: Iterable,
    duracao: float,
    ao_avancar: Callable[[float], None],
    inicio_do_pedaco: float = 0.0,
) -> list[dict]:
    """Cada segmento do modelo vira uma fala, e o fim dele diz quanto do áudio já foi."""
    falas: list[dict] = []
    for segmento in segmentos:
        falas.append(_fala(segmento, inicio_do_pedaco))
        if duracao > 0:
            ao_avancar(min(_COMPLETO, _COMPLETO * float(segmento.end) / duracao))
    return falas


def _contexto(falas: list[dict]) -> str | None:
    return " ".join(fala["texto"] for fala in falas[-_FALAS_DE_CONTEXTO:]) or None


def _fala(segmento, inicio_do_pedaco: float) -> dict:
    """Um segmento do modelo no formato da legenda: `start`/`end`/`texto`/`palavras`."""
    return {
        "start": inicio_do_pedaco + float(segmento.start),
        "end": inicio_do_pedaco + float(segmento.end),
        "texto": str(segmento.text).strip(),
        "palavras": _palavras(segmento, inicio_do_pedaco),
    }


def _palavras(segmento, inicio_do_pedaco: float) -> list[dict]:
    palavras: list[dict] = []
    for palavra in getattr(segmento, "words", None) or []:
        texto = str(getattr(palavra, "word", "")).strip()
        if texto:
            palavras.append(
                {
                    "texto": texto,
                    "inicio_seg": inicio_do_pedaco + float(getattr(palavra, "start", 0.0) or 0.0),
                    "fim_seg": inicio_do_pedaco + float(getattr(palavra, "end", 0.0) or 0.0),
                }
            )
    return palavras
