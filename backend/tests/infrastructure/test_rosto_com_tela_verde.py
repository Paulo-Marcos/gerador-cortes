"""Pano verde atrás da pessoa não é a faixa da live (RN-62).

A pessoa é desenhada sobre um pano com luz irregular e ruído, como o de uma câmera; a
faixa é chapada, como a da arte da live. O vídeo passa pelo ffmpeg antes de ser lido.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import cv2
import numpy as np
import pytest
from app.domain.short.arranjo_short import de_chave, montar_modelo
from app.domain.short.enquadramento_rosto import decidir_ponto_fixo
from app.domain.short.palco_short import montar_plano
from app.domain.short.rosto_no_recorte import LeituraDaCamera, posicionar
from app.infrastructure.detector_rosto import DeteccaoIndisponivel
from app.infrastructure.rosto_na_regiao import ler_regiao

from tests.infrastructure.test_acompanhar_rosto_na_live import (
    CAMERA,
    VERDE,
    _desenhar_rosto,
    _rodar,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="exige ffmpeg no PATH"),
]

OUTRO_VERDE = (70, 150, 60)
INSTANTES = [0.3, 0.8]


def _pano(cor: tuple[int, int, int], altura: int, largura: int) -> np.ndarray:
    """O pano: mais claro em cima, mais escuro nos lados, com ruído."""
    linhas = np.linspace(1.15, 0.8, altura)[:, None]
    colunas = 1 - 0.2 * np.abs(np.linspace(-1, 1, largura))[None, :]
    ruido = np.random.default_rng(7).normal(0, 4, (altura, largura, 1))
    return np.clip(np.array(cor) * (linhas * colunas)[..., None] + ruido, 0, 255).astype(np.uint8)


def _live(pasta: Path, camera: np.ndarray) -> Path:
    quadro = np.full((1080, 1920, 3), VERDE, np.uint8)
    x, y, w, h = (CAMERA[lado] for lado in "xywh")
    quadro[y : y + h, x : x + w] = camera
    cv2.imwrite(str(pasta / "q.png"), quadro)
    _rodar(
        ["ffmpeg", "-y", "-loop", "1", "-i", pasta / "q.png", "-t", "1.2", "-r", "10"]
        + ["-pix_fmt", "yuv420p", pasta / "live.mp4"]
    )
    return pasta / "live.mp4"


def _pessoa(camera: np.ndarray, x: int) -> np.ndarray:
    """Cabeça e ombros, até a borda de baixo."""
    cv2.ellipse(camera, (x, 814), (330, 300), 0, 180, 360, (90, 60, 50), -1)
    _desenhar_rosto(camera, x, 400, 200)
    return cv2.GaussianBlur(camera, (5, 5), 0)


def _posicionar(leitura):
    regioes = {"pessoa": CAMERA}
    plano = montar_plano(montar_modelo(de_chave("pessoa_em_janela"), regioes), regioes)
    veredito = decidir_ponto_fixo(leitura.quadros)
    return posicionar(plano, LeituraDaCamera(veredito.foco_x, veredito.motivo, leitura.livre))


@pytest.mark.asyncio
@pytest.mark.parametrize("cor", [OUTRO_VERDE, VERDE])
@pytest.mark.parametrize("x_da_pessoa", [600, 1250])
async def test_com_pano_verde_a_janela_vai_ao_rosto(tmp_path, cor, x_da_pessoa):
    live = _live(tmp_path, _pessoa(_pano(cor, 814, 1840), x_da_pessoa))

    leitura = await ler_regiao(live, CAMERA, INSTANTES)
    plano, rosto = _posicionar(leitura)

    assert (leitura.livre, leitura.verde_incerto) == ((0.0, 1.0), False)
    assert rosto.estado.value == "no_rosto"
    meio = plano.recortes[0].desloca[0] + 1080 / 2
    assert meio == pytest.approx(x_da_pessoa * 1080 / 814, abs=40)


@pytest.mark.asyncio
@pytest.mark.parametrize("lado", ["esquerda", "direita"])
async def test_a_faixa_ao_lado_do_pano_continua_de_fora(tmp_path, lado):
    camera = _pessoa(_pano(OUTRO_VERDE, 814, 1840), 600 if lado == "esquerda" else 1240)
    faixa = slice(0, 160) if lado == "esquerda" else slice(1680, 1840)
    camera[:, faixa] = VERDE

    leitura = await ler_regiao(_live(tmp_path, camera), CAMERA, INSTANTES)

    esperado = (160 / 1840, 1.0) if lado == "esquerda" else (0.0, 1680 / 1840)
    assert not leitura.verde_incerto
    assert leitura.livre == pytest.approx(esperado, abs=0.006)


@pytest.mark.asyncio
async def test_faixa_que_se_confunde_com_o_pano_e_duvida(tmp_path):
    camera = _pano(VERDE, 814, 1840)
    # A divisa some: do chapado da faixa ao pano, a cor muda aos poucos.
    peso = np.linspace(1, 0, 500)[None, :, None]
    camera[:, :500] = (np.array(VERDE) * peso + camera[:, :500] * (1 - peso)).astype(np.uint8)

    leitura = await ler_regiao(_live(tmp_path, _pessoa(camera, 1100)), CAMERA, INSTANTES)

    assert leitura.verde_incerto


@pytest.mark.asyncio
async def test_verde_reto_e_largo_demais_para_faixa_e_duvida(tmp_path):
    """O caso da auditoria do #648: fundo chapado e a pessoa entre 28% e 50%."""
    camera = np.full((814, 1840, 3), VERDE, np.uint8)
    camera[:, 515:920] = (110, 105, 100)

    leitura = await ler_regiao(_live(tmp_path, camera), CAMERA, INSTANTES)

    assert leitura.verde_incerto


@pytest.mark.asyncio
async def test_video_sem_quadro_legivel_e_falha_e_nao_falta_de_rosto(tmp_path, monkeypatch):
    live = _live(tmp_path, np.full((814, 1840, 3), 100, np.uint8))
    monkeypatch.setattr("app.infrastructure.detector_rosto.ler_quadro", lambda *_: None)

    with pytest.raises(DeteccaoIndisponivel):
        await ler_regiao(live, CAMERA, INSTANTES)
