"""D-1286: o faster-whisper devolve a live no formato da legenda, com tempo por palavra.

`snap_desvios`, `momento_da_frase`, `timeline_math` e o render do short leem
`palavras` de cada fala; a transcrição feita no computador precisa trazê-las como a
legenda do YouTube traz (D-337), com o fim de cada palavra de quebra.
"""

import wave
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pytest
from app.infrastructure import asr_local


@dataclass
class _Palavra:
    word: str
    start: float
    end: float


@dataclass
class _Segmento:
    start: float
    end: float
    text: str
    words: list = field(default_factory=list)


@dataclass
class _Info:
    duration: float


class _ModeloFake:
    """O `WhisperModel` de mentira: guarda o que recebeu e devolve duas falas."""

    recebido: dict = {}

    def __init__(self, nome, **opcoes):
        _ModeloFake.recebido = {"nome": nome, **opcoes}

    def transcribe(self, audio, **opcoes):
        _ModeloFake.recebido["audio"] = audio
        _ModeloFake.recebido.update(opcoes)
        segmentos = [
            _Segmento(0.5, 2.0, " Bom dia a todos.", [_Palavra(" Bom", 0.5, 0.8)]),
            _Segmento(30.0, 60.0, " Vamos falar da PLP.", [_Palavra(" Vamos", 30.0, 30.4)]),
        ]
        return iter(segmentos), _Info(duration=60.0)


@pytest.fixture
def modelo_fake(monkeypatch, tmp_path):
    async def extrair_audio(video_path, nome):
        wav = tmp_path / nome
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(np.zeros(1600, dtype=np.int16).tobytes())
        return wav

    monkeypatch.setattr(asr_local, "_extrair_audio", extrair_audio)
    monkeypatch.setattr(asr_local, "_classe_do_modelo", lambda: _ModeloFake)
    return tmp_path


@pytest.mark.asyncio
async def test_as_falas_vem_no_formato_da_legenda_com_tempo_por_palavra(modelo_fake):
    falas = await asr_local.transcrever_falas(Path("video.mkv"), lambda _p: None)

    assert falas == [
        {
            "start": 0.5,
            "end": 2.0,
            "texto": "Bom dia a todos.",
            "palavras": [{"texto": "Bom", "inicio_seg": 0.5, "fim_seg": 0.8}],
        },
        {
            "start": 30.0,
            "end": 60.0,
            "texto": "Vamos falar da PLP.",
            "palavras": [{"texto": "Vamos", "inicio_seg": 30.0, "fim_seg": 30.4}],
        },
    ]


@pytest.mark.asyncio
async def test_o_progresso_acompanha_o_fim_de_cada_fala(modelo_fake):
    avancos: list[float] = []

    await asr_local.transcrever_falas(Path("video.mkv"), avancos.append)

    assert avancos == [pytest.approx(100 * 2 / 60), 100.0]


@pytest.mark.asyncio
async def test_o_modelo_recebe_o_audio_ja_decodificado(modelo_fake):
    """O faster-whisper 1.2.1 abre caminho com `av.open(metadata_errors=...)`, que o
    PyAV 19 não aceita mais (TypeError medido em 13/12/2026). Com o áudio em array,
    o PyAV nem é chamado."""
    await asr_local.transcrever_falas(Path("video.mkv"), lambda _p: None)

    audio = _ModeloFake.recebido["audio"]
    assert isinstance(audio, np.ndarray)
    assert audio.dtype == np.float32


@pytest.mark.asyncio
async def test_pede_portugues_com_tempo_por_palavra(modelo_fake):
    await asr_local.transcrever_falas(Path("video.mkv"), lambda _p: None)

    assert _ModeloFake.recebido["language"] == "pt"
    assert _ModeloFake.recebido["word_timestamps"] is True


@pytest.mark.asyncio
async def test_o_wav_temporario_sai_da_pasta(modelo_fake):
    await asr_local.transcrever_falas(Path("video.mkv"), lambda _p: None)

    assert not list(modelo_fake.glob("*.wav"))


def test_sem_a_biblioteca_nao_esta_instalado(monkeypatch):
    monkeypatch.setattr(asr_local.importlib.util, "find_spec", lambda _nome: None)

    assert asr_local.instalado() is False
