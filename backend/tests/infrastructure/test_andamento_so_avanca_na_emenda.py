"""RN-69: a barra da montagem só avança, mesmo quando o ffmpeg informa um tempo menor.

No Windows ele escreveu 39,2 s depois de 39,59 s. E a leitura pode cair no meio da escrita
de um número, que fica com menos dígitos.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from app.infrastructure import emenda_das_passagens as emenda


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "escritas",
    [
        ["out_time_us=20000000\n", "out_time_us=39590000\n", "out_time_us=39200000\n"],
        ["out_time_us=20000000\n", "out_time_us=39", "590000\n"],
    ],
    ids=["o ffmpeg recua", "numero pela metade"],
)
async def test_a_barra_so_avanca(tmp_path, monkeypatch, escritas):
    avancos: list[float] = []

    async def ffmpeg(cmd, **_opcoes):
        if "-progress" in cmd:
            andamento = Path(cmd[cmd.index("-progress") + 1])
            for escrita in escritas:
                vistos = len(avancos)
                with andamento.open("a", encoding="utf-8") as arquivo:
                    arquivo.write(escrita)
                async with asyncio.timeout(5):
                    while len(avancos) == vistos:
                        await asyncio.sleep(0)
        Path(cmd[-1]).write_bytes(b"video")

    async def duracao(_video):
        return 40.0

    monkeypatch.setattr(emenda, "_OLHAR_A_CADA_SEG", 0.001)
    monkeypatch.setattr(emenda, "run_ffmpeg_simple", ffmpeg)
    monkeypatch.setattr(emenda, "probe_duracao", duracao)
    monkeypatch.setattr(emenda, "_livre_no_disco", lambda _pasta: 10**12)
    pedaco = emenda.Pedaco(tmp_path / "live.mkv", 0.0, 40.0)
    await emenda.emendar([pedaco], tmp_path / "saida" / "video.mkv", avancos.append)

    assert avancos == sorted(avancos)
    # Avançou de verdade: até o maior tempo informado, e daí ao fim.
    assert 0.95 * 39.59 / 40 == pytest.approx(max(a for a in avancos if a < 0.95))
    assert avancos[-1] == 1.0
