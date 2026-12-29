"""O palco nunca aparece com a janela do vídeo vazia, na troca de layout (RN-83).

A live de teste leva em cada quadro o próprio número, em faixas claras e escuras, e uma tira
branca. O teste lê, em cada quadro da grade, se a tira está lá e que quadro da live é aquele.
"""

import shutil
import subprocess
from fractions import Fraction
from pathlib import Path

import pytest
from app.infrastructure.render.ffmpeg_commands import (
    GradeSpec,
    _build_grade_plan_segmentado,
    _construir_segmentos_grade,
    _GradeLayout,
)
from app.infrastructure.render.ffmpeg_grade import _build_grade_segment_cmd
from app.infrastructure.render.imagem_no_zero import comecar_a_imagem_no_zero
from app.infrastructure.render.palco_derivados import ensure_derivados_palco
from app.infrastructure.render.video_encoder import VideoEncoder
from PIL import Image

DURACAO_SEG = 4.0
# A janela do palco mostra o centro da live, sem mudar de tamanho.
JANELA = {"x": 320, "y": 180, "w": 1280, "h": 720}
CANTO = {"x": 0, "y": 0, "w": 100, "h": 100}
FAIXA, CASAS = 120, 9
NUMERO = (
    f"geq=lum='if(gt(Y,72),235,if(eq(mod(floor(N/pow(2,floor((X-32)*10/{FAIXA}))),2),1),235,16))'"
    ":cb=128:cr=128"
)


def _rodar(comando: list, pasta: Path | None = None) -> bytes:
    return subprocess.run(
        [str(parte) for parte in comando], check=True, capture_output=True, timeout=240, cwd=pasta
    ).stdout


def _live(pasta: Path, taxa: str) -> Path:
    destino = pasta / "clip_raw.mkv"
    _rodar(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi"]
        + ["-i", f"color=s=192x108:r={taxa},format=yuv420p,{NUMERO},scale=1920:1080:flags=neighbor"]
        + ["-f", "lavfi", "-i", "sine=r=48000", "-t", DURACAO_SEG]
        + ["-c:v", "libx264", "-preset", "ultrafast", "-c:a", "pcm_s16le", destino]
    )
    return destino


def _palco(pasta: Path) -> Path:
    destino = pasta / "palco.png"
    imagem = Image.new("RGBA", (1920, 1080), (40, 60, 90, 255))
    x, y, w, h = (JANELA[lado] for lado in "xywh")
    imagem.paste((0, 0, 0, 0), (x, y, x + w, y + h))
    imagem.save(destino)
    return destino


def _gradear(
    pasta: Path, taxa: str, entradas: list[tuple[float, float]], *, precomposto: bool
) -> list[tuple[float, int, bool]]:
    """De cada quadro da grade: o instante, o número do quadro da live e se a janela tem vídeo."""
    telas = {"telas": 1, "crop_tela": JANELA, "slot_tela": JANELA}
    telas |= {"crop_facecam": CANTO, "slot_facecam": CANTO}
    regioes = [{**telas, "inicio": inicio, "fim": fim} for inicio, fim in entradas]
    palco = _palco(pasta)
    derivados = [ensure_derivados_palco(palco, regiao) for regiao in regioes] if precomposto else []
    assert all(derivados)
    layout = _GradeLayout(
        shared_regions=regioes,
        fg_paths_por_regiao=[palco] * len(regioes),
        has_any_fg=True,
        bg_png=None,
        unique_pngs=[palco],
        png_input_index=[0] * len(regioes),
        derivados_por_regiao=derivados,
    )
    grade = pasta / "clip_graded.mp4"
    plano = _build_grade_plan_segmentado(
        _live(pasta, taxa),
        grade,
        layout,
        _construir_segmentos_grade(regioes, DURACAO_SEG),
        GradeSpec(duracao_seg=DURACAO_SEG, encoder=VideoEncoder.LIBX264),
    )
    lista, conteudo = plano.concat_list
    lista.write_text(conteudo, encoding="utf-8")
    for passo in plano.steps:
        _rodar(passo.cmd, pasta)

    tempos = _rodar(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "frame=pts_time"]
        + ["-of", "default=nw=1:nk=1", grade]
    ).split()
    largura, altura = CASAS, 6
    imagem = _rodar(
        ["ffmpeg", "-v", "error", "-i", grade, "-fps_mode", "passthrough"]
        + ["-vf", f"crop={CASAS * FAIXA}:720:320:180,scale={largura}:{altura}:flags=area"]
        + ["-f", "rawvideo", "-pix_fmt", "gray", "-"]
    )
    quadros = []
    for ordem, tempo in enumerate(tempos):
        quadro = imagem[ordem * largura * altura : (ordem + 1) * largura * altura]
        numero = sum((quadro[2 * largura + casa] > 128) << casa for casa in range(CASAS))
        quadros.append((float(tempo), numero, min(quadro[-largura:]) > 180))
    return quadros


CASOS = {
    # Na tela, com uma casa decimal; presa a uma emenda do bruto.
    "digitada": [(0.0, 1.1), (1.1, 2.3), (2.9, 4.0)],
    "na_emenda": [(0.0, 1.113), (1.113, 2.327), (2.912, 4.0)],
}


@pytest.mark.integration
@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="precisa do ffmpeg")
@pytest.mark.parametrize("precomposto", [False, True], ids=["palco_png", "palco_precomposto"])
@pytest.mark.parametrize("entradas", CASOS.values(), ids=CASOS)
@pytest.mark.parametrize("taxa", ["30", "30000/1001", "60", "60000/1001"])
def test_a_janela_do_palco_tem_video_em_todos_os_quadros(tmp_path, taxa, entradas, precomposto):
    quadros = _gradear(tmp_path, taxa, entradas, precomposto=precomposto)

    vazios = [tempo for tempo, _, tem_video in quadros if not tem_video]
    assert vazios == []
    # A imagem segue junto da voz, que é contínua, e a duração é a mesma.
    atrasos = [tempo - float(numero / Fraction(taxa)) for tempo, numero, _ in quadros]
    assert max(map(abs, atrasos)) < 0.040
    assert quadros[-1][0] == pytest.approx(DURACAO_SEG, abs=0.05)


def test_so_a_imagem_da_live_passa_pelo_filtro():
    filtro = comecar_a_imagem_no_zero("[1:v]setsar=1[bg0]; [0:v]scale=1920:1080,split=2[a][b]")
    assert filtro == ("[1:v]setsar=1[bg0]; [0:v]fps=30:start_time=0,scale=1920:1080,split=2[a][b]")


@pytest.mark.parametrize("com_regiao", [True, False])
def test_so_o_trecho_com_regiao_passa_pelo_filtro(com_regiao: bool):
    """O trecho de vídeo cheio fica fora: numa live de 60, o filtro o baixaria para 30."""
    regiao = {"telas": 1, "crop_tela": JANELA, "slot_tela": JANELA}
    regiao |= {"crop_facecam": CANTO, "slot_facecam": CANTO, "inicio": 0.0, "fim": 1.0}
    comando = _build_grade_segment_cmd(
        Path("clip_raw.mkv"),
        Path("seg.ts"),
        GradeSpec(encoder=VideoEncoder.LIBX264),
        inicio=1.1,
        dur=1.0,
        region_rel=regiao if com_regiao else None,
        fg_png=None,
    )
    assert any("fps=30:start_time=0" in str(parte) for parte in comando) is com_regiao
