"""A voz não adianta a cada emenda do bruto (D-1312, issues #561 e #562).

O bruto tem lacunas no relógio do áudio: cada part tem o vídeo arredondado para o
quadro seguinte (`-fps_mode cfr`) e o áudio PCM com a duração exata, e o concat põe a
part seguinte no fim do vídeo. Quem reencoda esse áudio precisa PREENCHER as lacunas.
Com `aresample=async=1` e o `min_hard_comp` padrão (0,1 s), as amostras eram coladas e
a voz se adiantava emenda a emenda, em dente de serra de 0 a -100 ms (medido em duas
lives na D-1309). Roda o ffmpeg de verdade sobre um bruto sintético: bipe e clarão
nascem juntos na fonte e precisam chegar juntos (no máximo 1 quadro) em cada part.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
from array import array
from pathlib import Path

import pytest
from app.infrastructure.render.bruto_pipeline import build_bruto_pipeline
from app.infrastructure.render.ffmpeg_commands import (
    build_audio_offset_cmd,
    build_cinematic_grade_cmd,
)
from app.infrastructure.render.ffmpeg_grade import (
    GradeSpec,
    _build_grade_plan_segmentado,
    _GradeLayout,
)
from app.infrastructure.render.video_encoder import VideoEncoder

pytestmark = [
    pytest.mark.skipif(sys.platform != "win32", reason="o bruto roda num .bat"),
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg não está no PATH"),
    pytest.mark.integration,
]

FPS = 30
QUADRO = 1 / FPS
TAXA = 48000
# Cada part começa fora da grade de quadros e dura 24,5 quadros: o vídeo arredonda
# para 25 e sobra uma lacuna de ~meio quadro no áudio a cada emenda. Sete parts
# somam ~100 ms de lacunas, a amplitude inteira do dente de serra. O evento (bipe e
# clarão no segundo inteiro da fonte) cai no meio de cada part.
DURACAO_PART = 24.5 / FPS
SEGMENTOS = [(2 * i + 0.6 + 0.007 * i, 2 * i + 0.6 + 0.007 * i + DURACAO_PART) for i in range(7)]
GRADE = GradeSpec(encoder=VideoEncoder.LIBX264, hwaccel_decode=False)
PRAZO = 120


def _versao_maior_do_ffmpeg() -> int | None:
    """O número maior da versão do ffmpeg do PATH (`ffmpeg version 8.1-...` → 8)."""
    if shutil.which("ffmpeg") is None:
        return None
    primeira = (
        subprocess.run(
            ["ffmpeg", "-version"], stdin=subprocess.DEVNULL, capture_output=True, timeout=30
        )
        .stdout.decode(errors="replace")
        .splitlines()[:1]
    )
    achado = re.match(r"ffmpeg version n?(\d+)\.", primeira[0]) if primeira else None
    return int(achado.group(1)) if achado else None


# D-1316: no ffmpeg 9.1 (o do CI do Windows) a grade trava ao codificar o áudio do
# bruto, com o filtro novo e com o antigo; no 8.x (o da PROD) roda em segundos. Só a
# grade fica de fora, pela versão MEDIDA: o estouro do prazo continua falhando.
GRADE_TRAVA_NESTE_FFMPEG = pytest.mark.skipif(
    (_versao_maior_do_ffmpeg() or 0) >= 9,
    reason="D-1316: a grade trava no ffmpeg 9.x ao codificar o áudio do bruto",
)


def _rodar(cmd: list[str], cwd: Path | None = None, env: dict | None = None) -> bytes:
    """Roda um comando e devolve o stdout; travou ou falhou, o teste FALHA com o stderr.

    Saída em arquivo, não em pipe, e a árvore morre pelo PID no prazo: o ffmpeg do
    choco (CI) é um shim que lança o ffmpeg real como filho, e matar só o shim deixa o
    filho segurando os pipes, sem o `timeout` voltar. O prazo fica abaixo do
    `faulthandler_timeout` do pytest.ini (300 s), senão o worker cai antes e a causa
    some (D-1312).
    """
    with tempfile.TemporaryFile() as saida, tempfile.TemporaryFile() as erros:
        proc = subprocess.Popen(
            cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=saida, stderr=erros
        )
        try:
            codigo = proc.wait(timeout=PRAZO)
        except subprocess.TimeoutExpired:
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, timeout=30
            )
            proc.wait(timeout=30)
            codigo = None
        erros.seek(0)
        fim = erros.read()[-1500:].decode(errors="replace")
        if codigo is None:
            raise AssertionError(f"passou de {PRAZO} s\nCMD: {' '.join(cmd)}\n{fim}")
        if codigo != 0:
            raise AssertionError(f"saiu com {codigo}\nCMD: {' '.join(cmd)}\n{fim}")
        saida.seek(0)
        return saida.read()


def _ffmpeg(*args: str) -> None:
    _rodar(["ffmpeg", "-v", "error", "-y", "-nostdin", *args])


def _saida(*cmd: str) -> bytes:
    return _rodar(list(cmd))


@pytest.fixture(scope="module")
def bruto(tmp_path_factory) -> Path:
    pasta = tmp_path_factory.mktemp("bruto_d1312")
    fonte = pasta / "video.mkv"
    # Um clarão branco de 3 quadros e um bipe de 100 ms, os dois no segundo inteiro.
    _ffmpeg(
        "-f",
        "lavfi",
        "-i",
        f"color=c=black:s=64x36:r={FPS},format=gray,geq=lum='if(lt(mod(T,1),0.1),255,16)'",
        "-f",
        "lavfi",
        "-i",
        f"aevalsrc='if(lt(mod(t,1),0.1),0.8*sin(2*PI*1000*t),0)':s={TAXA}",
        "-t",
        "16",
        "-c:v",
        "libx264",
        "-g",
        "15",
        "-c:a",
        "pcm_s16le",
        str(fonte),
    )
    partes = pasta / "parts"
    partes.mkdir()
    pipeline = build_bruto_pipeline(
        video_path=fonte,
        out_path=pasta / "clip_raw.mkv",
        work_dir=pasta,
        tmp_dir=partes,
        segmentos=SEGMENTOS,
    )
    for caminho, conteudo in pipeline.files.items():
        caminho.write_text(conteudo, encoding="utf-8")
    ambiente = {
        k: v for k, v in os.environ.items() if k.upper() != "NODEFAULTCURRENTDIRECTORYINEXEPATH"
    }
    _rodar(pipeline.cmd, cwd=pasta, env=ambiente)
    return pasta / "clip_raw.mkv"


def _inicio_do_audio(video: Path) -> float:
    valor = _saida(
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "a:0",
        "-show_entries",
        "stream=start_time",
        "-of",
        "csv=p=0",
        str(video),
    )
    return float(valor.decode().strip() or 0)


def _claroes(video: Path) -> list[float]:
    """Instante do primeiro quadro claro de cada clarão, pelo PTS do quadro."""
    tempos = [
        float(linha.strip(","))
        for linha in _saida(
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "frame=pts_time",
            "-of",
            "csv=p=0",
            str(video),
        )
        .decode()
        .split()
    ]
    luma = _saida(
        "ffmpeg",
        "-v",
        "error",
        "-nostdin",
        "-i",
        str(video),
        "-map",
        "0:v:0",
        "-fps_mode",
        "passthrough",
        "-vf",
        "scale=1:1,format=gray",
        "-f",
        "rawvideo",
        "-",
    )
    assert len(luma) == len(tempos)
    return [t for i, t in enumerate(tempos) if luma[i] > 128 and (i == 0 or luma[i - 1] <= 128)]


def _bipes(video: Path) -> list[float]:
    """Início de cada bipe, tocando as amostras em sequência como um player."""
    amostras = array("h")
    amostras.frombytes(
        _saida(
            "ffmpeg",
            "-v",
            "error",
            "-nostdin",
            "-i",
            str(video),
            "-map",
            "0:a:0",
            "-ac",
            "1",
            "-ar",
            str(TAXA),
            "-f",
            "s16le",
            "-",
        )
    )
    inicio = _inicio_do_audio(video)
    bipes: list[float] = []
    ultimo = -1.0
    for i, valor in enumerate(amostras):
        t = inicio + i / TAXA
        if abs(valor) > 3000 and t - ultimo > 0.5:
            bipes.append(t)
        if abs(valor) > 3000:
            ultimo = t
    return bipes


def _descompassos(video: Path) -> list[float]:
    """Bipe menos clarão, em segundos, em cada part (negativo: a voz chega antes)."""
    claroes, bipes = _claroes(video), _bipes(video)
    assert len(claroes) == len(SEGMENTOS)
    assert len(bipes) == len(SEGMENTOS)
    return [round(b - c, 4) for b, c in zip(bipes, claroes, strict=True)]


def _dentro_de_um_quadro(descompassos: list[float], esperado: float = 0.0) -> bool:
    # A medida do clarão tem a resolução de um quadro; o bruto já pode trazer até um.
    return all(abs(d - esperado) <= QUADRO + 0.002 for d in descompassos)


def test_o_bruto_traz_lacunas_no_audio_mas_bipe_e_clarao_alinhados(bruto):
    """Controle: lido pelos timestamps, o bruto está certo; o defeito nasce depois."""
    claroes = _claroes(bruto)
    pacotes = _saida(
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "a:0",
        "-show_entries",
        "packet=pts_time,duration_time",
        "-of",
        "csv=p=0",
        str(bruto),
    ).split()
    fins = [(float(p), float(p) + float(d)) for p, d in (x.decode().split(",") for x in pacotes)]
    lacunas = [b[0] - a[1] for a, b in zip(fins, fins[1:], strict=False) if b[0] - a[1] > 0.001]

    assert len(claroes) == len(SEGMENTOS)
    assert len(lacunas) >= len(SEGMENTOS) - 2
    assert sum(lacunas) > 0.08


@GRADE_TRAVA_NESTE_FFMPEG
def test_grade_em_comando_unico_mantem_a_voz_no_quadro(bruto):
    saida = bruto.with_name("grade_unica.mp4")
    _rodar(build_cinematic_grade_cmd(bruto, saida, GRADE))

    descompassos = _descompassos(saida)

    assert _dentro_de_um_quadro(descompassos), descompassos


@GRADE_TRAVA_NESTE_FFMPEG
def test_grade_segmentada_mantem_a_voz_no_quadro_na_ultima_part(bruto):
    saida = bruto.with_name("grade_segmentada.mp4")
    # Um segmento de grade só: o que se mede aqui é o áudio do passo de concat/mux.
    # Cada borda entre segmentos pode somar um quadro ao vídeo, e isso é outra
    # medida, que não é a das lacunas do áudio.
    layout = _GradeLayout(
        shared_regions=[],
        fg_paths_por_regiao=[],
        has_any_fg=False,
        bg_png=None,
        unique_pngs=[],
        png_input_index=[],
    )
    plano = _build_grade_plan_segmentado(bruto, saida, layout, [(0.0, 30.0, None)], GRADE)
    assert plano.concat_list is not None
    caminho, conteudo = plano.concat_list
    caminho.write_text(conteudo, encoding="utf-8")
    for passo in plano.steps:
        _rodar(passo.cmd, cwd=saida.parent)

    descompassos = _descompassos(saida)

    assert _dentro_de_um_quadro(descompassos[-1:]), descompassos
    assert _dentro_de_um_quadro(descompassos), descompassos


def test_offset_do_operador_fica_constante_em_todas_as_parts(bruto):
    """O offset reescreve o bruto, que os shorts leem: +100 ms tem de valer em toda part."""
    saida = bruto.with_name("clip_raw_offset.mkv")
    _rodar(build_audio_offset_cmd(bruto, saida, 100))

    descompassos = _descompassos(saida)

    assert _dentro_de_um_quadro(descompassos, esperado=0.1), descompassos
