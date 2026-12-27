"""D-1343: quem pede o PNG enquanto ele está sendo gravado recebe o arquivo inteiro."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from app.services import palco_short_png, youtube_palco


@pytest.fixture
def gravando(tmp_path: Path, monkeypatch):
    """Um gerador que grava em duas partes; o evento avisa quando a primeira já está no disco."""
    metade_no_disco = asyncio.Event()

    async def gerar(destino: Path, _props_path: str):
        destino.write_bytes(b"metade")
        metade_no_disco.set()
        await asyncio.sleep(0.05)
        destino.write_bytes(b"inteiro")
        return 0, ""

    monkeypatch.setattr(palco_short_png, "_rodar_node", gerar)
    monkeypatch.setattr(palco_short_png, "_cache_dir", lambda: tmp_path)
    monkeypatch.setattr(palco_short_png, "_componentes_do_canal", dict)
    monkeypatch.setattr(youtube_palco, "_rodar_gerador", gerar)
    monkeypatch.setattr(youtube_palco, "_cache_dir", lambda: tmp_path)
    monkeypatch.setattr(youtube_palco, "_com_componentes_do_canal", lambda props: props)
    return metade_no_disco


def _do_short(_tmp_path: Path):
    return palco_short_png.obter("linho", [{"x": 0, "y": 0, "w": 1080, "h": 960}])


def _do_horizontal(tmp_path: Path):
    return youtube_palco._ensure_png_para_props({}, destino=tmp_path / "chave.png")


@pytest.mark.asyncio
@pytest.mark.parametrize("pedir", [_do_short, _do_horizontal])
async def test_o_png_so_e_entregue_depois_de_gravado_por_inteiro(gravando, tmp_path, pedir):
    primeiro = asyncio.create_task(pedir(tmp_path))
    await asyncio.wait_for(gravando.wait(), timeout=5)

    segundo = await pedir(tmp_path)

    assert segundo.read_bytes() == b"inteiro"
    assert await primeiro == segundo
