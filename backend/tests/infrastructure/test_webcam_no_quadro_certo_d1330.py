"""D-1330: a webcam corrigida traz, em TODO quadro, o quadro certo da fonte.

O outro arquivo mede o atraso por um clarão a cada 2 s, e com 700 ms (21 quadros
exatos). A auditoria do PR mostrou o que ele não vê: o MKV guarda o tempo em
milissegundos inteiros, 22 quadros são 733,33 ms, e com 733 a webcam repetia um quadro
em cada três e às vezes começava o trecho sem correção. Aqui cada quadro da fonte traz o
seu número na webcam e na tela, e a diferença entre os dois tem de ser sempre a mesma.
"""

import shutil
import sys
from pathlib import Path

import pytest
from app.infrastructure.render.bruto_pipeline import RemendoDaWebcam

from tests.infrastructure.test_webcam_corrigida_no_bruto_d1330 import (
    ALTURA,
    FPS,
    LARGURA,
    _gerar,
    _quadros,
    _rodar,
)

pytestmark = [
    pytest.mark.skipif(sys.platform != "win32", reason="o bruto roda num .bat"),
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg não está no PATH"),
    pytest.mark.integration,
]

BITS = 9
WEBCAM = (16, 32, 32 * BITS, 32)
FAIXA_DA_TELA_Y = 128
DURACAO_DA_FONTE = 14
# Começos em fases diferentes da grade de quadros: é a fase que decide o arredondamento.
SEGMENTOS = [(1.013, 2.2), (3.227, 4.4), (5.0, 6.2), (7.617, 8.8), (9.951, 11.1)]


@pytest.fixture(scope="module")
def numerada(tmp_path_factory) -> Path:
    """Cada quadro escreve o próprio número em binário, na webcam e embaixo, na tela."""
    video = tmp_path_factory.mktemp("numerada_d1330") / "video.mkv"
    x, y, w, h = WEBCAM
    na_webcam = f"between(X,{x},{x + w - 1})*between(Y,{y},{y + h - 1})"
    na_tela = f"between(X,{x},{x + w - 1})*between(Y,{FAIXA_DA_TELA_Y},{FAIXA_DA_TELA_Y + h - 1})"
    bit = f"mod(floor(N/pow(2,floor((X-{x})/32))),2)"
    luma = f"if({na_webcam}+{na_tela},40+160*{bit},80)"
    _rodar(
        ["ffmpeg", "-v", "error", "-y", "-nostdin", "-f", "lavfi", "-i"]
        + [f"color=c=black:s={LARGURA}x{ALTURA}:r={FPS},format=gray,geq=lum='{luma}'"]
        + ["-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono", "-t", str(DURACAO_DA_FONTE)]
        + ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-g", "15"]
        + ["-c:a", "pcm_s16le", str(video)]
    )
    return video


def _numero(quadro: bytes, y: int) -> int:
    linha = (y + 16) * LARGURA
    return sum((quadro[linha + WEBCAM[0] + 32 * b + 16] > 120) << b for b in range(BITS))


def _adiantos(quadros: list[bytes]) -> list[int]:
    """Quantos quadros a webcam está à frente da tela, em cada quadro do bruto."""
    return [_numero(q, WEBCAM[1]) - _numero(q, FAIXA_DA_TELA_Y) for q in quadros]


def _por_segmento(valores: list[int], segmentos) -> list[list[int]]:
    fatias, inicio = [], 0
    for ini, fim in segmentos:
        # A contagem de cada part é a do cfr: arredonda, e uma sobra não muda o meio.
        fim_da_fatia = inicio + round((fim - ini) * FPS)
        fatias.append(valores[inicio:fim_da_fatia])
        inicio = fim_da_fatia
    return fatias


@pytest.mark.parametrize(
    ("atraso_ms", "quadros"), [(733, 22), (133, 4), (767, 23), (750, 22), (-733, -22)]
)
def test_nenhum_quadro_da_webcam_repete_nem_escapa_da_correcao(
    numerada, tmp_path, atraso_ms, quadros
):
    remendo = RemendoDaWebcam(WEBCAM, (atraso_ms,) * len(SEGMENTOS))
    adiantos = _adiantos(_quadros(_gerar(numerada, tmp_path, SEGMENTOS, remendo)))
    assert len(adiantos) > 150
    assert set(adiantos) == {quadros}


def test_cada_trecho_usa_o_seu_atraso_e_o_de_zero_fica_como_na_fonte(numerada, tmp_path):
    remendo = RemendoDaWebcam(WEBCAM, (733, 0, 133, 0, 733))
    adiantos = _adiantos(_quadros(_gerar(numerada, tmp_path, SEGMENTOS, remendo)))
    fatias = _por_segmento(adiantos, SEGMENTOS)
    # As pontas ficam de fora: a contagem do cfr pode diferir em um quadro por part.
    assert [set(f[3:-3]) for f in fatias] == [{22}, {0}, {4}, {0}, {22}]


def test_quando_a_fonte_acaba_a_webcam_volta_ao_quadro_original(numerada, tmp_path):
    # 12,5 a 14 s: a fonte adiantada em 733 ms acaba em 13,27 s. Dali em diante a webcam
    # é a do próprio quadro; congelada, ela ficaria cada vez mais para trás da tela.
    remendo = RemendoDaWebcam(WEBCAM, (733,))
    adiantos = _adiantos(_quadros(_gerar(numerada, tmp_path, [(12.5, 14.0)], remendo)))
    assert set(adiantos[:20]) == {22}
    assert set(adiantos[-15:]) == {0}
    assert set(adiantos) == {22, 0}
