"""RN-69: a barra da montagem anda dentro da passagem, e não só ao fim de cada uma."""

from __future__ import annotations

import shutil
import subprocess

import pytest
from app.infrastructure import emenda_das_passagens as emenda

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="precisa do ffmpeg"),
]


@pytest.mark.asyncio
async def test_uma_passagem_so_ja_mostra_o_andamento(tmp_path, monkeypatch):
    fonte = tmp_path / "fonte.mkv"
    subprocess.run(
        [
            *("ffmpeg", "-v", "error", "-nostdin", "-y"),
            *("-f", "lavfi", "-i", "testsrc2=s=1280x720:r=30:d=40"),
            *("-f", "lavfi", "-i", "sine=d=40", "-c:v", "libx264", "-preset", "ultrafast"),
            *("-c:a", "aac", str(fonte)),
        ],
        check=True,
        timeout=120,
    )
    monkeypatch.setattr(emenda, "_OLHAR_A_CADA_SEG", 0.1)
    avancos: list[float] = []
    destino = tmp_path / "saida" / "video.mkv"
    await emenda.emendar([emenda.Pedaco(fonte, 0.0, 40.0)], destino, avancos.append)

    no_meio = [a for a in avancos if 0 < a < 0.95]
    assert len(set(no_meio)) >= 2
    assert avancos == sorted(avancos)
    assert avancos[-1] == 1.0
    # O arquivo do andamento sai com as partes.
    assert [a.name for a in destino.parent.iterdir()] == ["video.mkv"]
