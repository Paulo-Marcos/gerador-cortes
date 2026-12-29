"""RN-34: a normalização do volume não desloca a voz perto do fim.

O `loudnorm` carimba errado o que ainda guardava quando o áudio acaba: abria até 99 ms de
silêncio a uns 3 s do fim, e a voz seguia atrasada em relação à imagem dali em diante.
"""

import math
import shutil
import subprocess
import wave
from array import array

import pytest
from app.infrastructure.render.ffmpeg_overlay import _LOUDNORM_YOUTUBE, build_compose_and_encode_cmd
from app.infrastructure.render.ffmpeg_short import build_composicao_short_cmd
from app.infrastructure.render.video_encoder import VideoEncoder

pytestmark = [
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg não está no PATH"),
    pytest.mark.integration,
]

TAXA = 48000
# Longe de um múltiplo de 100 ms: é o que falta para ele que virava silêncio (aqui, 90 ms).
DURACAO = 12.31
_BIPES = [0.5 + k for k in range(12)]


def _ffmpeg(*args) -> bytes:
    comando = ["ffmpeg", "-v", "error", "-nostdin", "-y", *map(str, args)]
    return subprocess.run(comando, check=True, capture_output=True, timeout=120).stdout


@pytest.fixture(scope="module")
def fala(tmp_path_factory):
    """Um bipe por segundo, sobre um fundo baixo para o volume ter o que medir."""
    amostras = array("h")
    for i in range(round(DURACAO * TAXA)):
        t = i / TAXA
        forte = any(b <= t < b + 0.1 for b in _BIPES)
        amostras.append(round((9000 if forte else 90) * math.sin(2 * math.pi * 440 * t)))
    destino = tmp_path_factory.mktemp("fala") / "fala.wav"
    with wave.open(str(destino), "wb") as arquivo:
        arquivo.setparams((1, 2, TAXA, 0, "NONE", ""))
        arquivo.writeframes(amostras.tobytes())
    return destino


def _amostras(video) -> array:
    """O áudio no relógio do arquivo, como o player toca."""
    relogio = "aresample=async=1:min_hard_comp=0.001:first_pts=0"
    lido = _ffmpeg("-i", video, "-vn", "-ac", 1, "-ar", TAXA, "-af", relogio, "-f", "s16le", "-")
    return array("h", lido)


def _atraso_de_cada_bipe_ms(video) -> list[float]:
    tocado = _amostras(video)
    atrasos = []
    for bipe in _BIPES:
        inicio = round((bipe - 0.3) * TAXA)
        trecho = tocado[inicio : inicio + round(0.6 * TAXA)]
        meio = max(abs(a) for a in trecho) / 2
        onde = next(i for i, a in enumerate(trecho) if abs(a) > meio)
        atrasos.append(round((onde / TAXA - 0.3) * 1000, 1))
    return atrasos


def _final(fala, pasta):
    base = pasta / "base.mp4"
    _ffmpeg(
        *("-f", "lavfi", "-i", f"color=blue:s=1920x1080:r=30:d={DURACAO}", "-i", fala),
        *("-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", base),
    )
    final = pasta / "final.mp4"
    comando = build_compose_and_encode_cmd(base, [], [], final, encoder=VideoEncoder.LIBX264)
    subprocess.run(comando, check=True, capture_output=True, timeout=120)
    return final


def _short(fala, pasta):
    base, overlay, short = pasta / "base.mp4", pasta / "overlay.mov", pasta / "short.mp4"
    _ffmpeg(
        *("-f", "lavfi", "-i", f"color=blue:s=1080x1920:r=30:d={DURACAO}", "-i", fala),
        *("-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", base),
    )
    _ffmpeg(
        *("-f", "lavfi", "-i", f"color=black@0:s=1080x1920:r=30:d={DURACAO},format=yuva444p10le"),
        *("-c:v", "prores_ks", "-profile:v", "4444", overlay),
    )
    comando = build_composicao_short_cmd(base, overlay, short)
    subprocess.run(comando, check=True, capture_output=True, timeout=120)
    return short


@pytest.mark.parametrize("montar", [_final, _short], ids=["final", "short"])
def test_a_voz_toca_no_lugar_do_comeco_ao_fim(fala, tmp_path, montar):
    pronto = montar(fala, tmp_path)
    atrasos = _atraso_de_cada_bipe_ms(pronto)
    assert max(atrasos) - min(atrasos) <= 5, atrasos
    # E o áudio não encolhe nem passa do vídeo mais que um pacote do AAC.
    assert abs(len(_amostras(pronto)) / TAXA - DURACAO) <= 0.025


def test_o_som_e_o_mesmo_amostra_por_amostra(fala):
    """O conserto mexe só no relógio: volume, pico e o fim da fala ficam como eram."""
    so_o_ganho = _LOUDNORM_YOUTUBE.split(",")[0]
    assert so_o_ganho.startswith("loudnorm=")
    antes, depois = (
        _ffmpeg("-i", fala, "-af", filtro, "-ar", 192000, "-f", "s16le", "-")
        for filtro in (so_o_ganho, _LOUDNORM_YOUTUBE)
    )
    assert depois == antes
    assert len(depois) // 2 == round(DURACAO * 192000)
