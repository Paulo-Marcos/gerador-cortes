"""D-1292: o corte entre dois pedaços do áudio cai no silêncio, e nada se perde (RN-49)."""

import wave
from contextlib import contextmanager

import numpy as np
import pytest
from app.infrastructure import audio_em_pedacos
from app.infrastructure.audio_em_pedacos import TAXA, em_pedacos


@pytest.fixture(autouse=True)
def pedaco_de_dez_segundos(monkeypatch):
    monkeypatch.setattr(audio_em_pedacos, "PEDACO_SEG", 10)
    monkeypatch.setattr(audio_em_pedacos, "BUSCA_DO_SILENCIO_SEG", 5)


@contextmanager
def _audio(tmp_path, amostras: np.ndarray):
    caminho = tmp_path / "live.wav"
    with wave.open(str(caminho), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(TAXA)
        w.writeframes(amostras.astype(np.int16).tobytes())
    with wave.open(str(caminho), "rb") as w:
        yield w


def _fala_com_pausa(segundos: float, pausa: tuple[float, float]) -> np.ndarray:
    t = np.arange(int(segundos * TAXA)) / TAXA
    som = 8000 * np.sin(2 * np.pi * 220 * t)
    som[(t >= pausa[0]) & (t < pausa[1])] *= 0.01
    return som


def test_corta_no_meio_da_pausa(tmp_path):
    with _audio(tmp_path, _fala_com_pausa(16, pausa=(7.0, 7.6))) as audio:
        pedacos = list(em_pedacos(audio))

    assert len(pedacos) == 2
    assert 7.0 < pedacos[1].inicio_seg < 7.6


def test_a_pausa_longe_do_fim_nao_encurta_o_pedaco(tmp_path):
    """Só o fim do pedaço é procurado: uma pausa no começo faria pedaços minúsculos."""
    with _audio(tmp_path, _fala_com_pausa(16, pausa=(1.0, 2.0))) as audio:
        primeiro = next(em_pedacos(audio))

    assert 5.0 <= primeiro.duracao_seg <= 10.0


def test_nada_se_perde_nem_se_repete(tmp_path):
    som = np.random.default_rng(1).integers(-9000, 9000, 37 * TAXA)
    with _audio(tmp_path, som) as audio:
        pedacos = list(em_pedacos(audio))

    juntos = np.concatenate([p.amostras for p in pedacos]) * 32768
    assert np.array_equal(juntos.astype(np.int16), som.astype(np.int16))
    assert all(p.amostras.dtype == np.float32 for p in pedacos)
    assert [p.inicio_seg for p in pedacos] == pytest.approx(
        np.cumsum([0.0] + [p.duracao_seg for p in pedacos[:-1]])
    )


def test_o_audio_curto_vai_inteiro(tmp_path):
    with _audio(tmp_path, _fala_com_pausa(10, pausa=(7.0, 7.6))) as audio:
        (unico,) = em_pedacos(audio)

    assert (unico.inicio_seg, unico.duracao_seg) == (0.0, 10.0)


def test_sem_audio_nao_ha_pedaco(tmp_path):
    with _audio(tmp_path, np.zeros(0)) as audio:
        assert list(em_pedacos(audio)) == []
