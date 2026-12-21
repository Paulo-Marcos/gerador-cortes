"""TEMPORÁRIO (D-1312): qual parte da grade trava no ffmpeg 9.1 do CI. Sai antes do merge."""

import subprocess
import time
from pathlib import Path

import pytest
from app.infrastructure.render.ffmpeg_basic import FILTRO_AUDIO_SEM_LACUNAS
from app.infrastructure.render.ffmpeg_commands import build_cinematic_grade_cmd

from tests.infrastructure.test_audio_sem_lacunas_d1312 import GRADE, bruto, pytestmark  # noqa: F401

VELHO = "aresample=async=1:first_pts=0"


def _grade(b: Path, saida: Path, filtro: str = FILTRO_AUDIO_SEM_LACUNAS) -> list[str]:
    cmd = build_cinematic_grade_cmd(b, saida, GRADE)
    return [filtro if arg == FILTRO_AUDIO_SEM_LACUNAS else arg for arg in cmd]


def _so_audio(b: Path, saida: Path, filtro: str, *extra: str) -> list[str]:
    return ["ffmpeg", "-y", "-nostdin", "-i", str(b), "-vn", "-af", filtro, "-c:a", "aac",
            "-b:a", "192k", *extra, str(saida)]  # fmt: skip


VARIANTES = {
    "grade_novo": lambda b, d: _grade(b, d / "g_novo.mp4"),
    "grade_velho": lambda b, d: _grade(b, d / "g_velho.mp4", VELHO),
    "grade_novo_sem_ar": lambda b, d: [
        a for a in _grade(b, d / "g_sem_ar.mp4") if a not in ("-ar", "48000")
    ],
    "grade_sem_audio": lambda b, d: (
        [
            a
            for a in _grade(b, d / "g_an.mp4")
            if a
            not in ("-af", FILTRO_AUDIO_SEM_LACUNAS, "-c:a", "aac", "-b:a", "192k", "-ar", "48000")
        ][:-1]
        + ["-an", str(d / "g_an.mp4")]
    ),
    "audio_novo_mp4_ar": lambda b, d: _so_audio(
        b, d / "a1.mp4", FILTRO_AUDIO_SEM_LACUNAS, "-ar", "48000"
    ),
    "audio_velho_mp4_ar": lambda b, d: _so_audio(b, d / "a2.mp4", VELHO, "-ar", "48000"),
    "audio_novo_mkv": lambda b, d: _so_audio(b, d / "a3.mkv", FILTRO_AUDIO_SEM_LACUNAS),
    "audio_novo_mp4": lambda b, d: _so_audio(b, d / "a4.mp4", FILTRO_AUDIO_SEM_LACUNAS),
}


@pytest.mark.parametrize("nome", list(VARIANTES))
def test_diag(bruto, nome):  # noqa: F811
    cmd = VARIANTES[nome](bruto, bruto.parent)
    versao = subprocess.run(
        ["ffmpeg", "-version"], capture_output=True, text=True, timeout=30
    ).stdout.splitlines()[0]
    inicio = time.monotonic()
    try:
        res = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
        estado = f"saiu {res.returncode}"
        fim = res.stderr[-600:].decode(errors="replace")
    except subprocess.TimeoutExpired as erro:
        estado = "TRAVOU (60 s)"
        fim = (erro.stderr or b"")[-1500:].decode(errors="replace")
    gasto = time.monotonic() - inicio
    pytest.fail(f"DIAG {nome}: {estado} em {gasto:.1f} s | {versao}\nCMD: {' '.join(cmd)}\n{fim}")
