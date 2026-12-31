"""A imagem do vídeo final acompanha a voz, em qualquer taxa de quadros da live (RN-82).

Cada quadro da live leva o próprio número pintado em faixas claras e escuras. O teste lê o
número em cada quadro do vídeo final e compara o tempo dele nos dois arquivos.
"""

import shutil
import subprocess
from fractions import Fraction
from pathlib import Path

import pytest
from app.infrastructure.render.ffmpeg_commands import build_compose_and_encode_cmd
from app.infrastructure.render.video_encoder import VideoEncoder

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="precisa do ffmpeg"),
]

LARGURA, ALTURA = 1920, 1080
FAIXA, CASAS = 120, 10
DURACAO_SEG = 5
# A cena cobre só o rodapé, para não tapar os números.
CENA_DE, CENA_ATE = 2.0, 3.5
NUMERO = (
    f"geq=lum='if(eq(mod(floor(N/pow(2,floor(X*{LARGURA}/W/{FAIXA}))),2),1),235,16)':cb=128:cr=128"
)


def _rodar(comando: list) -> bytes:
    return subprocess.run(
        [str(parte) for parte in comando], check=True, capture_output=True, timeout=240
    ).stdout


def _live(pasta: Path, taxa: str) -> Path:
    destino = pasta / "graded.mp4"
    _rodar(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi"]
        + ["-i", f"color=s=192x108:r={taxa},format=yuv420p,{NUMERO},scale={LARGURA}:{ALTURA}"]
        + ["-f", "lavfi", "-i", "sine=r=48000", "-t", DURACAO_SEG]
        + ["-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", destino]
    )
    return destino


def _cena(pasta: Path) -> Path:
    destino = pasta / "cena.mov"
    _rodar(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi"]
        + ["-i", f"color=c=white@0:s={LARGURA}x{ALTURA}:r=30,format=rgba"]
        + ["-vf", "drawbox=x=0:y=900:w=iw:h=180:color=white@1:t=fill:replace=1"]
        + ["-t", CENA_ATE - CENA_DE, "-c:v", "prores_ks", "-profile:v", "4444", destino]
    )
    return destino


def _compor(pasta: Path, taxa: str, *, com_cena: bool) -> list[tuple[int, bool]]:
    """O número da live em cada quadro do final, e se a cena está nele."""
    final = pasta / "final.mp4"
    _rodar(
        build_compose_and_encode_cmd(
            _live(pasta, taxa),
            [_cena(pasta)] if com_cena else [],
            [{"start_sec": CENA_DE, "end_sec": CENA_ATE}] if com_cena else [],
            final,
            encoder=VideoEncoder.LIBX264,
        )
    )
    largura, altura = CASAS, 6
    imagem = _rodar(
        ["ffmpeg", "-v", "error", "-i", final, "-fps_mode", "passthrough"]
        + ["-vf", f"crop={CASAS * FAIXA}:{ALTURA}:0:0,scale={largura}:{altura}:flags=area"]
        + ["-f", "rawvideo", "-pix_fmt", "gray", "-"]
    )
    quadros = []
    for inicio in range(0, len(imagem), largura * altura):
        quadro = imagem[inicio : inicio + largura * altura]
        numero = sum((quadro[largura + casa] > 128) << casa for casa in range(CASAS))
        quadros.append((numero, min(quadro[-largura:]) > 180))
    return quadros


@pytest.mark.parametrize("com_cena", [False, True], ids=["sem_cena", "com_cena"])
@pytest.mark.parametrize("taxa", ["60", "60000/1001", "50", "30", "30000/1001", "25"])
def test_a_imagem_fica_a_menos_de_um_quadro_da_voz(tmp_path, taxa, com_cena):
    quadros = _compor(tmp_path, taxa, com_cena=com_cena)

    atrasos = [n / 30 - float(numero / Fraction(taxa)) for n, (numero, _) in enumerate(quadros)]
    # Antes, a live de 60 fps ficava 50 ms atrás, do quarto quadro até o fim.
    assert max(atrasos) < 0.034
    assert min(atrasos) > -0.034
    assert abs(sum(atrasos) / len(atrasos)) < 0.018
    assert abs(len(quadros) / 30 - DURACAO_SEG) < 0.04
    if com_cena:
        # Entrava até 67 ms depois.
        na_tela = [n / 30 for n, (_, cena) in enumerate(quadros) if cena]
        assert na_tela[0] == pytest.approx(CENA_DE, abs=0.034)
        assert na_tela[-1] == pytest.approx(CENA_ATE, abs=0.034)


@pytest.mark.parametrize("taxa", ["60", "30"])
def test_a_live_de_60_perde_um_quadro_sim_um_nao_e_a_de_30_nenhum(tmp_path, taxa):
    quadros = [numero for numero, _ in _compor(tmp_path, taxa, com_cena=False)]
    passo = int(taxa) // 30
    assert quadros == [n * passo for n in range(DURACAO_SEG * 30)]
