"""RN-69: com várias passagens, a barra da montagem só sobe."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from app.infrastructure import emenda_das_passagens as emenda


@pytest.mark.asyncio
async def test_a_segunda_passagem_continua_de_onde_a_primeira_parou(tmp_path, monkeypatch):
    """O ffmpeg é trocado por quem escreve o andamento dele: 5 s de cada passagem de 10 s."""

    async def _ffmpeg(cmd, **_):
        if "-progress" in cmd:
            andamento = Path(cmd[cmd.index("-progress") + 1])
            andamento.write_text("out_time_us=5000000\nprogress=continue\n", encoding="utf-8")
            await asyncio.sleep(0.1)
        Path(cmd[-1]).write_bytes(b"parte")

    async def _duracao(_video):
        return 20.0

    monkeypatch.setattr(emenda, "_OLHAR_A_CADA_SEG", 0.01)
    monkeypatch.setattr(emenda, "run_ffmpeg_simple", _ffmpeg)
    monkeypatch.setattr(emenda, "probe_duracao", _duracao)
    avancos: list[float] = []
    pedacos = [emenda.Pedaco(tmp_path / f"{n}.mkv", 0.0, 10.0) for n in ("a", "b")]
    await emenda.emendar(pedacos, tmp_path / "saida" / "video.mkv", avancos.append)

    # Meio da 1ª, fim dela, meio da 2ª, fim dela, e a junção.
    vistos = list(dict.fromkeys(round(a, 4) for a in avancos))
    assert vistos == [0.2375, 0.475, 0.7125, 0.95, 1.0]
