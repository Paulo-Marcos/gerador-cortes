"""TEMPORÁRIO (D-1312): qual parte da grade trava no ffmpeg 9.1 do CI. Sai antes do merge.

O ffmpeg do choco é um shim que lança o ffmpeg real como filho: no timeout, a árvore
morre pelo PID (`taskkill /T`), e o stderr vai para arquivo, não para pipe.
"""

import subprocess
import time
from pathlib import Path

import pytest
from app.infrastructure.render.ffmpeg_basic import FILTRO_AUDIO_SEM_LACUNAS
from app.infrastructure.render.ffmpeg_commands import build_cinematic_grade_cmd

from tests.infrastructure.test_audio_sem_lacunas_d1312 import GRADE, bruto, pytestmark  # noqa: F401

VELHO = "aresample=async=1:first_pts=0"
SO_AUDIO = ("-af", FILTRO_AUDIO_SEM_LACUNAS, "-c:a", "aac", "-b:a", "192k", "-ar", "48000")


def _grade(b: Path, saida: Path, filtro: str = FILTRO_AUDIO_SEM_LACUNAS) -> list[str]:
    cmd = build_cinematic_grade_cmd(b, saida, GRADE)
    return [filtro if arg == FILTRO_AUDIO_SEM_LACUNAS else arg for arg in cmd]


def _sem(cmd: list[str], *tirar: str) -> list[str]:
    return [a for a in cmd if a not in tirar]


def _so_audio(b: Path, saida: Path, filtro: str, *extra: str) -> list[str]:
    return ["ffmpeg", "-y", "-nostdin", "-i", str(b), "-vn", "-af", filtro, "-c:a", "aac",
            "-b:a", "192k", *extra, str(saida)]  # fmt: skip


def _sonda(b: Path, d: Path) -> list[str]:
    return ["ffprobe", "-v", "error", "-show_entries",
            "stream=index,codec_name,start_time,duration,time_base:format=duration,start_time",
            "-show_entries", "packet=stream_index,pts_time,dts_time,duration_time",
            "-of", "csv=p=0", str(b)]  # fmt: skip


VARIANTES = {
    "sonda_bruto": _sonda,
    "grade_novo": lambda b, d: _grade(b, d / "g_novo.mp4"),
    "grade_velho": lambda b, d: _grade(b, d / "g_velho.mp4", VELHO),
    "grade_novo_sem_cfr": lambda b, d: _sem(_grade(b, d / "g_vfr.mp4"), "-fps_mode", "cfr"),
    "grade_sem_audio": lambda b, d: (
        _sem(_grade(b, d / "g_an.mp4"), *SO_AUDIO)[:-1] + ["-an", str(d / "g_an.mp4")]
    ),
    "audio_novo_mp4_ar": lambda b, d: _so_audio(
        b, d / "a1.mp4", FILTRO_AUDIO_SEM_LACUNAS, "-ar", "48000"
    ),
    "audio_velho_mp4_ar": lambda b, d: _so_audio(b, d / "a2.mp4", VELHO, "-ar", "48000"),
}


@pytest.mark.parametrize("nome", list(VARIANTES))
def test_diag(bruto, nome):  # noqa: F811
    cmd = VARIANTES[nome](bruto, bruto.parent)
    erro_txt = bruto.parent / f"diag_{nome}.txt"
    inicio = time.monotonic()
    with erro_txt.open("wb") as destino:
        proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=destino, stderr=destino)
        try:
            estado = f"saiu {proc.wait(timeout=45)}"
        except subprocess.TimeoutExpired:
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, timeout=30
            )
            proc.wait(timeout=30)
            estado = "TRAVOU (45 s)"
    gasto = time.monotonic() - inicio
    texto = erro_txt.read_bytes().decode(errors="replace")
    trecho = texto[:2500] if nome == "sonda_bruto" else texto[-1500:]
    pytest.fail(f"DIAG {nome}: {estado} em {gasto:.1f} s\nCMD: {' '.join(cmd)}\n{trecho}")
