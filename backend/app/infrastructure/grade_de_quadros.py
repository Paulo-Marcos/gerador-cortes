"""Onde caem os quadros de um vídeo: a taxa, o começo da imagem e a duração (RN-81)."""

from __future__ import annotations

import asyncio
import json
import subprocess
from fractions import Fraction
from pathlib import Path

from app.domain.corte.quadros_inteiros import GradeDeQuadros, tem_quadro_previsivel

_TIMEOUT_DA_SONDA_SEG = 60


class QuadroImprevisivel(Exception):
    """Não dá para saber em que instantes caem os quadros. A mensagem vai para o log."""


async def ler_grade(video: Path) -> GradeDeQuadros:
    """Levanta `QuadroImprevisivel` quando a taxa varia demais ou o arquivo não se lê."""
    # Em thread: o loop do uvicorn no Windows não abre subprocesso (D-369).
    return montar_grade(await asyncio.to_thread(_sondar, video))


def _sondar(video: Path) -> str:
    cmd = [
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=r_frame_rate,avg_frame_rate,start_time:format=start_time,duration",
        "-of", "json", str(video),
    ]  # fmt: skip
    try:
        return subprocess.run(  # noqa: S603 — comando montado por nós
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=_TIMEOUT_DA_SONDA_SEG,
            check=True,
        ).stdout
    except (OSError, subprocess.SubprocessError) as erro:
        raise QuadroImprevisivel("não consegui ler a taxa de quadros da live") from erro


def montar_grade(resposta_do_ffprobe: str) -> GradeDeQuadros:
    try:
        dados = json.loads(resposta_do_ffprobe)
        imagem, arquivo = dados["streams"][0], dados["format"]
        taxa, media = Fraction(imagem["r_frame_rate"]), Fraction(imagem["avg_frame_rate"])
        previsivel = tem_quadro_previsivel(taxa, media)
        # O `-ss` conta a partir do começo do arquivo, que é o da voz quando ela vem antes.
        fase = float(imagem.get("start_time") or 0) - float(arquivo.get("start_time") or 0)
        duracao = float(arquivo["duration"]) if arquivo.get("duration") else None
    except (ValueError, KeyError, IndexError, TypeError, AttributeError, ZeroDivisionError) as erro:
        raise QuadroImprevisivel("a live não diz a taxa de quadros") from erro
    if not previsivel:
        raise QuadroImprevisivel(
            f"a taxa de quadros da live varia (declarada {float(taxa):.2f}, "
            f"média {float(media):.2f})"
        )
    return GradeDeQuadros(taxa, fase, duracao)
