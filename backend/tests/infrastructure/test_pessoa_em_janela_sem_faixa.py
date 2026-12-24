"""A faixa verde da live não chega ao short com a pessoa em janela (ffmpeg real).

O bruto imita a live da D-957: a câmera numa janela entre a barra do canal e a
faixa "CHAVE PIX", as duas verdes.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from app.domain.short.arranjo_short import de_chave, montar_modelo
from app.domain.short.palco_short import montar_plano
from app.infrastructure.render.ffmpeg_short import FUNDO_ECO, build_palco_vertical_cmd
from PIL import Image

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="exige ffmpeg no PATH"),
]

CAMERA = {"x": 40, "y": 140, "w": 1840, "h": 814}
QUADRO_TODO = {"x": 0, "y": 0, "w": 1920, "h": 1080}
FUNDO = "0x303848"


def _rodar(cmd: list) -> None:
    subprocess.run([str(c) for c in cmd], check=True, capture_output=True, timeout=120)


@pytest.fixture(scope="module")
def live(tmp_path_factory) -> Path:
    caminho = tmp_path_factory.mktemp("live") / "live.mp4"
    camera = "drawbox=x={x}:y={y}:w={w}:h={h}:color=0xb0a090:t=fill".format(**CAMERA)
    _rodar(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "color=0x20c040:s=1920x1080:r=30:d=0.3"]
        + ["-vf", camera, caminho]
    )
    return caminho


def _quadro(live: Path, pasta: Path, arranjo: str, pessoa: dict, fundo: str) -> Image.Image:
    regioes = {"pessoa": pessoa}
    plano = montar_plano(montar_modelo(de_chave(arranjo), regioes), regioes)
    _rodar(
        build_palco_vertical_cmd(
            live,
            pasta / "short.mp4",
            inicio_seg=0.0,
            duracao_seg=0.2,
            plano=plano,
            fundo_cor=fundo,
            filtro=None,
        )
    )
    _rodar(["ffmpeg", "-y", "-i", pasta / "short.mp4", "-frames:v", "1", pasta / "q.png"])
    return Image.open(pasta / "q.png").convert("RGB")


def _linhas_verdes(quadro: Image.Image) -> int:
    pontos = (quadro.getpixel((540, y)) for y in range(quadro.height))
    return sum(g > r + 40 and g > b + 40 for r, g, b in pontos)


@pytest.mark.parametrize("fundo", [FUNDO, FUNDO_ECO])
def test_a_faixa_verde_nao_aparece_na_janela_nem_no_fundo(live, tmp_path, fundo):
    assert _linhas_verdes(_quadro(live, tmp_path, "pessoa_em_janela", CAMERA, fundo)) == 0


def test_em_cima_e_embaixo_aparece_o_fundo_do_palco(live, tmp_path):
    quadro = _quadro(live, tmp_path, "pessoa_em_janela", CAMERA, FUNDO)

    for y in (100, 1800):
        assert quadro.getpixel((540, y)) == pytest.approx((48, 56, 72), abs=6)
    assert quadro.getpixel((540, 892))[0] > 150


def test_a_medida_enxerga_o_verde_da_tela_cheia_aberta(live, tmp_path):
    """Contraprova: com o quadro todo em tela cheia, que é a queixa, há verde."""
    assert _linhas_verdes(_quadro(live, tmp_path, "cheia", QUADRO_TODO, FUNDO)) > 300
