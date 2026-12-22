"""D-1323: a curva boca x voz de uma janela.

O sinal da convenção é o que decide para que lado o bruto vai corrigir; por
isso ele é provado de ponta a ponta com sinais de atraso conhecido.
"""

import shutil
import subprocess

import numpy as np
import pytest
from app.domain.projeto.sincronia_da_live import (
    LAG_MAX_QUADROS,
    JanelaMedida,
    achar_degraus,
)
from app.infrastructure.sincronia_da_boca import curva_de_correlacao, medir_janela


def _eventos(n=600, seed=3):
    rng = np.random.default_rng(seed)
    return rng.random(n) ** 8  # picos esparsos, como sílabas


def _pico_em_quadros(curva):
    return int(np.argmax(curva)) - LAG_MAX_QUADROS


def test_voz_que_vem_depois_da_boca_da_pico_positivo():
    boca = _eventos()
    voz = np.roll(boca, 7)  # a voz chega 7 quadros depois
    assert _pico_em_quadros(curva_de_correlacao(boca, voz)) == 7


def test_voz_que_vem_antes_da_boca_da_pico_negativo():
    boca = _eventos()
    voz = np.roll(boca, -12)
    assert _pico_em_quadros(curva_de_correlacao(boca, voz)) == -12


def test_imagem_atrasada_vira_degrau_de_atraso_positivo():
    # De ponta a ponta: curvas desta camada, base sincronizada e um trecho com a
    # imagem 20 quadros atrás da voz (voz antes da boca), viram degrau de +667 ms.
    janelas = []
    for i in range(150):
        boca = _eventos(seed=i)
        atraso_da_imagem = 20 if 60 <= i < 110 else 0
        voz = np.roll(boca, -atraso_da_imagem) + np.random.default_rng(1000 + i).random(600) * 0.3
        janelas.append(JanelaMedida(i * 60.0, curva_de_correlacao(boca, voz)))
    degraus = achar_degraus(janelas)
    assert len(degraus) == 1
    assert abs(degraus[0].atraso_ms - 667) <= 34


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="sem ffmpeg")
def test_janela_sem_rosto_nao_tem_curva(tmp_path):
    video = tmp_path / "sem_rosto.mkv"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=30:d=22"]
        + ["-f", "lavfi", "-i", "sine=f=440:d=22", "-c:v", "libx264", "-preset", "ultrafast"]
        + ["-c:a", "aac", "-shortest", str(video)],
        check=True,
        timeout=120,
    )
    assert medir_janela(video, 0.0, (0, 0, 320, 240)) is None


def test_video_inexistente_nao_derruba(tmp_path):
    assert medir_janela(tmp_path / "nao_existe.mkv", 0.0, (0, 0, 64, 64)) is None
