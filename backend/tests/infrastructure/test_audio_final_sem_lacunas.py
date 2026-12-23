"""O áudio do vídeo final não tem lacunas, no corte horizontal e no short.

O arquivo que chega à composição pode trazer um buraco curto de carimbo em cada
emenda. O player que ignora os carimbos cola as amostras, e a voz adianta mais a
cada emenda. Aqui o áudio é lido como esse player lê: só os pacotes, sem carimbo.
"""

import shutil
import subprocess
import wave
from array import array
from pathlib import Path

import pytest
from app.infrastructure.render.ffmpeg_commands import build_compose_and_encode_cmd
from app.infrastructure.render.ffmpeg_short import build_composicao_short_cmd
from app.infrastructure.render.video_encoder import VideoEncoder

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="precisa do ffmpeg"),
]

TAXA = 48000
BIPE_SEG = 9.0
# Oito buracos de 20 ms, um por segundo: sem preencher, o bipe adianta 160 ms.
BURACOS = "+".join(f"between(t,{s}.0,{s}.015)" for s in range(1, 9))


def _ffmpeg(*argumentos: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-nostdin", *argumentos], check=True, timeout=60)


@pytest.fixture
def base_com_lacunas(tmp_path: Path) -> Path:
    base = tmp_path / "base.mkv"
    _ffmpeg(
        *("-f", "lavfi", "-i", "color=s=64x64:r=30:d=10", "-f", "lavfi", "-i"),
        f"aevalsrc='if(gte(t,{BIPE_SEG}),0.8*sin(2*PI*1000*t),0)':s={TAXA}:n=960:d=10",
        *("-af", f"aselect='not({BURACOS})'", "-c:v", "libx264", "-c:a", "pcm_s16le", str(base)),
    )
    return base


def _bipe_para_quem_ignora_o_carimbo(video: Path) -> float:
    pacotes, wav = video.with_suffix(".aac"), video.with_suffix(".wav")
    _ffmpeg("-i", str(video), "-vn", "-c:a", "copy", str(pacotes))
    _ffmpeg("-i", str(pacotes), "-ac", "1", str(wav))
    with wave.open(str(wav), "rb") as arquivo:
        amostras = array("h", arquivo.readframes(arquivo.getnframes()))
        limiar = max(map(abs, amostras)) / 2
        return next(i for i, a in enumerate(amostras) if abs(a) > limiar) / arquivo.getframerate()


def _comando(formato: str, base: Path, saida: Path) -> list[str]:
    if formato == "horizontal":
        return build_compose_and_encode_cmd(base, [], [], saida, encoder=VideoEncoder.LIBX264)
    camada = base.with_name("camada.mov")
    _ffmpeg(
        "-f",
        "lavfi",
        "-i",
        "color=c=black@0:s=64x64:r=30:d=10,format=rgba",
        "-c:v",
        "qtrle",
        str(camada),
    )
    return build_composicao_short_cmd(base, camada, saida)


@pytest.mark.parametrize("formato", ["horizontal", "short"])
def test_a_voz_depois_de_oito_emendas_nao_adianta(formato, base_com_lacunas, tmp_path):
    saida = tmp_path / f"{formato}.mp4"

    subprocess.run(
        _comando(formato, base_com_lacunas, saida), check=True, capture_output=True, timeout=60
    )

    # O AAC sem carimbo começa com 21 ms de preparo do codificador.
    assert _bipe_para_quem_ignora_o_carimbo(saida) == pytest.approx(BIPE_SEG, abs=0.04)
