"""RN-56: o buraco de som de cada emenda não adianta a voz que a conferência lê (D-1312)."""

import shutil
import subprocess

import numpy as np
import pytest
from app.infrastructure.sincronia_da_boca import DURACAO_DA_JANELA_SEG, FPS, _energia_da_voz

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="exige ffmpeg no PATH"),
]

BIPES = (3.0, 11.0, 17.0)


def _gravar(arquivo, filtro):
    """Bipes de 0,2 s em instantes conhecidos; `filtro` tira o som das emendas."""
    t = np.arange(int(DURACAO_DA_JANELA_SEG) * 16000) / 16000
    fala = sum(((t >= b) & (t < b + 0.2)) * np.sin(2 * np.pi * 1000 * t) for b in BIPES)
    pcm = (fala * 12000).astype(np.int16)
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "s16le", "-ar", "16000", "-ac", "1", "-i", "-"]
    cmd += ["-af", filtro, "-c:a", "pcm_s16le", str(arquivo)]
    subprocess.run(cmd, input=pcm.tobytes(), check=True, timeout=60)


def _comecos(voz):
    alto = voz > voz.max() / 2
    return np.flatnonzero(alto[1:] & ~alto[:-1]) + 1


@pytest.mark.parametrize(
    "filtro",
    # O contínuo é a live: nela a leitura não pode mudar.
    ["anull", "asetnsamples=160,aselect='not(between(mod(t,2),1,1.03))'"],
    ids=["continuo", "com_emendas"],
)
def test_a_voz_fica_no_instante_em_que_toca(tmp_path, filtro):
    video = tmp_path / "bruto.mkv"
    _gravar(video, filtro)
    esperado = [b * FPS for b in BIPES]
    assert np.abs(_comecos(_energia_da_voz(video, 0.0)) - esperado).max() <= 1
