"""D-1343: dois cortes que pedem o mesmo PNG do palco não se bloqueiam."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from app.services import youtube_palco

PROPS = {"fundo": "aurora", "placa": {"nome": "", "papel": ""}, "telas": 1}


@pytest.fixture
def gerador(tmp_path: Path, monkeypatch):
    """Um gerador lento; `codigos` diz como sai cada geração, na ordem."""
    chamadas: list[Path] = []
    codigos: list[int] = []

    async def gerar(destino: Path, _props_path: str):
        chamadas.append(destino)
        codigo = codigos.pop(0) if codigos else 0
        await asyncio.sleep(0.05)
        if codigo == 0:
            destino.write_bytes(b"png")
        return codigo, "saida do gerador"

    monkeypatch.setattr(youtube_palco, "_rodar_gerador", gerar)
    monkeypatch.setattr(youtube_palco, "_cache_dir", lambda: tmp_path)
    monkeypatch.setattr(youtube_palco, "_com_componentes_do_canal", lambda props: props)
    return chamadas, codigos


async def _dois_renders(destino: Path):
    return await asyncio.gather(
        youtube_palco._ensure_png_para_props(PROPS, destino=destino),
        youtube_palco._ensure_png_para_props(PROPS, destino=destino),
    )


@pytest.mark.asyncio
async def test_o_segundo_espera_e_usa_o_png_do_primeiro(gerador, tmp_path):
    chamadas, _ = gerador
    destino = tmp_path / "chave.png"

    assert await _dois_renders(destino) == [destino, destino]
    assert chamadas == [destino]


@pytest.mark.asyncio
async def test_se_o_primeiro_falha_o_segundo_tenta_por_conta_propria(gerador, tmp_path):
    chamadas, codigos = gerador
    codigos.append(1)
    destino = tmp_path / "chave.png"

    primeiro, segundo = await _dois_renders(destino)

    assert isinstance(primeiro, youtube_palco.PalcoPngFalha)
    assert primeiro.saida == "saida do gerador"
    assert segundo == destino
    assert chamadas == [destino, destino]
