"""RN-56: o buraco de som de cada emenda não adianta a voz que a conferência lê (D-1312)."""

import shutil
import subprocess

import numpy as np
import pytest
from app.domain.projeto.conferencia_do_bruto import JANELAS_MINIMAS, Situacao, avaliar
from app.domain.projeto.sincronia_da_live import JanelaMedida
from app.infrastructure.sincronia_da_boca import (
    DURACAO_DA_JANELA_SEG,
    FPS,
    _energia_da_voz,
    calcular_curva_de_correlacao,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="exige ffmpeg no PATH"),
]

BIPES = (3.0, 11.0, 17.0)


EMENDAS = "asetnsamples=160,aselect='not(between(mod(t,2),1,1.03))'"


def _gravar(arquivo, pcm, filtro):
    """`filtro` tira o som das emendas."""
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "s16le", "-ar", "16000", "-ac", "1", "-i", "-"]
    cmd += ["-af", filtro, "-c:a", "pcm_s16le", str(arquivo)]
    subprocess.run(cmd, input=pcm.astype(np.int16).tobytes(), check=True, timeout=60)


def _bipar():
    """Bipes de 0,2 s em instantes conhecidos."""
    t = np.arange(int(DURACAO_DA_JANELA_SEG) * 16000) / 16000
    fala = sum(((t >= b) & (t < b + 0.2)) * np.sin(2 * np.pi * 1000 * t) for b in BIPES)
    return fala * 12000


def _comecos(voz):
    alto = voz > voz.max() / 2
    return np.flatnonzero(alto[1:] & ~alto[:-1]) + 1


@pytest.mark.parametrize(
    "filtro",
    # O contínuo é a live: nela a leitura não pode mudar.
    ["anull", EMENDAS],
    ids=["continuo", "com_emendas"],
)
def test_a_voz_fica_no_instante_em_que_toca(tmp_path, filtro):
    video = tmp_path / "bruto.mkv"
    _gravar(video, _bipar(), filtro)
    esperado = [b * FPS for b in BIPES]
    assert np.abs(_comecos(_energia_da_voz(video, 0.0)) - esperado).max() <= 1


@pytest.mark.parametrize(
    ("sobra_ms", "situacao"), [(0, "no_tempo"), (120, "no_tempo"), (300, "fora"), (-300, "fora")]
)
def test_o_veredito_com_muitas_emendas(tmp_path, sobra_ms, situacao):
    """Dez emendas por janela. Sem preencher os buracos, os 120 ms passavam dos 150."""
    ao_todo = int(JANELAS_MINIMAS * DURACAO_DA_JANELA_SEG)
    sorteio = np.random.default_rng(5)
    silabas = sorteio.random((ao_todo + 2) * 5) ** 4

    def fala(t):
        return np.interp(t + 1, np.arange(len(silabas)) * 0.2, silabas)

    t = np.arange(ao_todo * 16000) / 16000
    video = tmp_path / "bruto.mkv"
    _gravar(video, fala(t) * sorteio.normal(0, 6000, len(t)), EMENDAS)

    janelas = []
    for inicio in np.arange(JANELAS_MINIMAS) * DURACAO_DA_JANELA_SEG:
        quadros = inicio + np.arange(int(DURACAO_DA_JANELA_SEG * FPS)) / FPS
        boca = np.abs(np.diff(fala(quadros - sobra_ms / 1000)))
        voz = np.abs(np.diff(_energia_da_voz(video, inicio)))[: len(boca)]
        janelas.append(JanelaMedida(inicio, calcular_curva_de_correlacao(boca, voz)))
    conferencia = avaliar(janelas, None)
    assert conferencia.situacao is Situacao(situacao)
    assert abs(conferencia.sobra_ms - sobra_ms) <= 34
