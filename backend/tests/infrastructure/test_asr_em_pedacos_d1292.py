"""D-1292: a live longa vai ao modelo em pedaços, e cancelar para o modelo (RN-49).

O faster-whisper calcula o espectrograma de tudo o que recebe: com a live inteira, a
memória crescia com a duração (3,26 GB em 10 min, 4,62 GB em 30 min, medido pela
auditoria da D-1290). E quem cancelava pela Fila deixava o modelo rodando até o fim,
com a vez da próxima live presa.
"""

import asyncio
import threading
import wave
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pytest
from app.infrastructure import asr_local, audio_em_pedacos

_TAXA = 16000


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
    language: str = "pt"


class _Modelo:
    """O `WhisperModel` de mentira: uma fala por segundo do áudio que recebe.

    `soltar` segura a segunda fala, para o teste cancelar com o modelo no meio.
    """

    criados = 0
    recebidos: list = []
    idiomas: list = []
    contextos: list = []
    falas_feitas = 0
    na_primeira_fala: threading.Event
    soltar: threading.Event | None = None

    def __init__(self, *_a, **_kw):
        type(self).criados += 1

    def transcribe(self, audio, *, language, initial_prompt=None, **_opcoes):
        _Modelo.contextos.append(initial_prompt)
        _Modelo.recebidos.append(audio)
        _Modelo.idiomas.append(language)
        duracao = len(audio) / _TAXA
        return self._falas(duracao), _Info(duracao)

    def _falas(self, duracao):
        for s in range(int(duracao)):
            if _Modelo.soltar is not None and s == 1:
                _Modelo.na_primeira_fala.set()
                _Modelo.soltar.wait(5)
            _Modelo.falas_feitas += 1
            yield _Segmento(s, s + 1.0, f" fala {s}", [_Palavra(" fala", s, s + 0.5)])


def _gravar(caminho: Path, amostras: np.ndarray) -> None:
    with wave.open(str(caminho), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(_TAXA)
        w.writeframes(amostras.astype(np.int16).tobytes())


def _som(segundos: float) -> np.ndarray:
    t = np.arange(int(segundos * _TAXA)) / _TAXA
    return 8000 * np.sin(2 * np.pi * 220 * t)


@pytest.fixture
def live(monkeypatch, tmp_path):
    """Uma live de 10 s que o app lê em pedaços de 4 s, com o modelo de mentira."""
    monkeypatch.setattr(audio_em_pedacos, "PEDACO_SEG", 4)
    monkeypatch.setattr(audio_em_pedacos, "BUSCA_DO_SILENCIO_SEG", 2)
    estado = {"amostras": _som(10.0)}

    async def extrair_audio(video_path, nome):
        wav = video_path.with_name(nome)
        _gravar(wav, estado["amostras"])
        return wav

    monkeypatch.setattr(asr_local, "_extrair_audio", extrair_audio)
    monkeypatch.setattr(asr_local, "_classe_do_modelo", lambda: _Modelo)
    _Modelo.criados, _Modelo.falas_feitas = 0, 0
    _Modelo.recebidos, _Modelo.idiomas, _Modelo.contextos = [], [], []
    _Modelo.na_primeira_fala, _Modelo.soltar = threading.Event(), None
    estado["video"] = tmp_path / "video.mkv"
    yield estado
    if _Modelo.soltar is not None:
        _Modelo.soltar.set()


def _ignorar(_progresso: float) -> None:
    pass


async def _ate(condicao) -> None:
    async def esperar():
        while not condicao():
            await asyncio.sleep(0.01)

    await asyncio.wait_for(esperar(), 5)


# ─── em pedaços ──────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_o_modelo_nunca_recebe_mais_que_um_pedaco(live):
    await asr_local.transcrever_falas(live["video"], _ignorar)

    assert len(_Modelo.recebidos) > 1
    assert max(len(a) for a in _Modelo.recebidos) <= 4 * _TAXA
    assert sum(len(a) for a in _Modelo.recebidos) == len(live["amostras"])
    assert _Modelo.criados == 1, "o modelo é carregado uma vez por live"


@pytest.mark.asyncio
async def test_o_tempo_das_falas_e_palavras_conta_do_comeco_da_live(live):
    falas = await asr_local.transcrever_falas(live["video"], _ignorar)

    segundo = len(_Modelo.recebidos[0]) / _TAXA
    primeira_do_segundo = next(f for f in falas[1:] if f["texto"] == "fala 0")
    assert primeira_do_segundo["start"] == pytest.approx(segundo)
    assert primeira_do_segundo["end"] == pytest.approx(segundo + 1)
    assert primeira_do_segundo["palavras"] == [
        {
            "texto": "fala",
            "inicio_seg": pytest.approx(segundo),
            "fim_seg": pytest.approx(segundo + 0.5),
        }
    ]
    assert [f["start"] for f in falas] == sorted(f["start"] for f in falas)


@pytest.mark.asyncio
async def test_o_progresso_e_da_live_e_nao_do_pedaco(live):
    avancos: list[float] = []

    await asr_local.transcrever_falas(live["video"], avancos.append)

    assert avancos == sorted(avancos)
    assert avancos[0] == pytest.approx(10.0)
    assert 90 < avancos[-1] <= 100


@pytest.mark.asyncio
async def test_sem_idioma_configurado_vale_o_do_primeiro_pedaco(live, monkeypatch):
    monkeypatch.setattr(asr_local.settings, "asr_idioma", "")

    await asr_local.transcrever_falas(live["video"], _ignorar)

    assert _Modelo.idiomas[0] is None
    assert set(_Modelo.idiomas[1:]) == {"pt"}


@pytest.mark.asyncio
async def test_cada_pedaco_leva_o_fim_do_texto_do_anterior(live):
    """Como o modelo já faz entre as janelas de um áudio só: o corte não apaga o assunto."""
    falas = await asr_local.transcrever_falas(live["video"], _ignorar)

    do_primeiro = [f["texto"] for f in falas if f["start"] < len(_Modelo.recebidos[0]) / _TAXA]
    assert _Modelo.contextos[0] is None
    assert _Modelo.contextos[1] == " ".join(do_primeiro[-10:])


@pytest.mark.asyncio
async def test_pedaco_sem_fala_nao_escolhe_o_idioma_da_live(live, monkeypatch):
    """Num trecho mudo a detecção chuta: português saía em inglês (auditoria do #541)."""
    monkeypatch.setattr(asr_local.settings, "asr_idioma", "")
    transcrever = _Modelo.transcribe

    def com_abertura_muda(self, audio, **opcoes):
        falas, info = transcrever(self, audio, **opcoes)
        if len(_Modelo.recebidos) == 1:
            return iter(()), _Info(info.duration, language="en")
        return falas, info

    monkeypatch.setattr(_Modelo, "transcribe", com_abertura_muda)

    await asr_local.transcrever_falas(live["video"], _ignorar)

    assert _Modelo.idiomas[:2] == [None, None]
    assert set(_Modelo.idiomas[2:]) == {"pt"}


# ─── cancelar ────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_cancelar_para_o_modelo_e_apaga_o_audio(live, monkeypatch):
    # Um pedaço só, com dez falas: quem para é a conferência entre falas.
    monkeypatch.setattr(audio_em_pedacos, "PEDACO_SEG", 10)
    _Modelo.soltar = threading.Event()
    tarefa = asyncio.create_task(asr_local.transcrever_falas(live["video"], _ignorar))
    await _ate(_Modelo.na_primeira_fala.is_set)

    tarefa.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(tarefa, 1)
    _Modelo.soltar.set()
    await _ate(lambda: not asr_local._UM_POR_VEZ.locked())

    assert _Modelo.falas_feitas == 2, "parou na fala em que estava"
    await _ate(lambda: not list(live["video"].parent.glob("*.wav")))


@pytest.mark.asyncio
async def test_cancelada_a_proxima_live_ganha_a_vez(live):
    _Modelo.soltar = threading.Event()
    primeira = asyncio.create_task(asr_local.transcrever_falas(live["video"], _ignorar))
    await _ate(_Modelo.na_primeira_fala.is_set)
    segunda = asyncio.create_task(asr_local.transcrever_falas(live["video"], _ignorar))
    await asyncio.sleep(0.05)
    assert _Modelo.criados == 1, "a segunda espera a vez"

    primeira.cancel()
    # `cancel()` só agenda: sem esperar, o modelo seria solto antes do aviso.
    await asyncio.wait([primeira], timeout=5)
    _Modelo.soltar.set()
    falas = await asyncio.wait_for(segunda, 5)

    assert len(falas) > 5
    assert _Modelo.falas_feitas == 2 + len(falas), "a cancelada não seguiu até o fim antes"


@pytest.mark.asyncio
async def test_cancelar_quem_espera_a_vez_nao_carrega_o_modelo(live):
    with asr_local._UM_POR_VEZ:
        tarefa = asyncio.create_task(asr_local.transcrever_falas(live["video"], _ignorar))
        await _ate(lambda: list(live["video"].parent.glob("*.wav")))
        await asyncio.sleep(0.05)
        tarefa.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(tarefa, 1)
        # Ainda com a vez de outra live: a thread sai da espera sozinha.
        await _ate(lambda: not list(live["video"].parent.glob("*.wav")))

    await asyncio.sleep(0.2)
    assert _Modelo.criados == 0, "com a vez livre, a cancelada não a pega"


@pytest.mark.asyncio
async def test_recomecar_a_mesma_live_nao_disputa_o_audio_da_cancelada(live):
    """A cancelada ainda apaga o áudio dela depois: o de quem recomeçou é outro arquivo."""
    _Modelo.soltar = threading.Event()
    primeira = asyncio.create_task(asr_local.transcrever_falas(live["video"], _ignorar))
    await _ate(_Modelo.na_primeira_fala.is_set)
    da_primeira = set(live["video"].parent.glob("*.wav"))
    primeira.cancel()

    segunda = asyncio.create_task(asr_local.transcrever_falas(live["video"], _ignorar))
    await _ate(lambda: set(live["video"].parent.glob("*.wav")) - da_primeira)
    _Modelo.soltar.set()

    assert len(await asyncio.wait_for(segunda, 5)) > 5


# ─── o áudio temporário ──────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_a_sobra_de_um_app_derrubado_sai_na_proxima_transcricao(live):
    sobra = live["video"].with_name("asr_live_velho.wav")
    _gravar(sobra, _som(0.1))

    await asr_local.transcrever_falas(live["video"], _ignorar)

    assert not sobra.exists()


@pytest.mark.asyncio
async def test_a_extracao_que_falha_nao_deixa_audio_pela_metade(monkeypatch, tmp_path):
    async def ffmpeg_que_falha(cmd, **_opcoes):
        Path(cmd[-1]).write_bytes(b"metade")
        raise RuntimeError("ffmpeg falhou")

    monkeypatch.setattr(asr_local, "run_ffmpeg_simple", ffmpeg_que_falha)

    with pytest.raises(RuntimeError, match="ffmpeg falhou"):
        await asr_local.transcrever_falas(tmp_path / "video.mkv", _ignorar)

    assert not list(tmp_path.glob("*.wav"))
