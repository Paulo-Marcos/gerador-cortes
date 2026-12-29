"""D-1343: dois shorts com o mesmo palco, renderizando juntos, saem os dois com ele."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from app.services import palco_short_png

JANELAS = [{"x": 0, "y": 0, "w": 1080, "h": 960}]
FIRE = {"estilo": "limpo", "marcas": {"fire": True, "leitura": False}}


@pytest.fixture
def gerador(tmp_path: Path, monkeypatch):
    """Um gerador lento; `codigos` diz como sai cada geração, na ordem."""
    chamadas: list[Path] = []
    codigos: list[int] = []

    async def rodar(destino: Path, _props_path: str):
        chamadas.append(destino)
        codigo = codigos.pop(0) if codigos else 0
        await asyncio.sleep(0.05)
        if codigo == 0:
            destino.write_bytes(b"png")
        return codigo, "saida do gerador"

    monkeypatch.setattr(palco_short_png, "_rodar_node", rodar)
    monkeypatch.setattr(palco_short_png, "_cache_dir", lambda: tmp_path)
    monkeypatch.setattr(palco_short_png, "_componentes_do_canal", lambda: FIRE)
    return chamadas, codigos


async def _dois_shorts():
    return await asyncio.gather(
        palco_short_png.obter("linho", JANELAS), palco_short_png.obter("linho", JANELAS)
    )


@pytest.mark.asyncio
async def test_o_segundo_short_espera_e_sai_com_o_palco_do_primeiro(gerador):
    chamadas, _ = gerador

    primeiro, segundo = await _dois_shorts()

    assert primeiro is not None
    assert segundo == primeiro
    assert chamadas == [primeiro]


@pytest.mark.asyncio
async def test_se_o_primeiro_falha_o_segundo_short_tenta_por_conta_propria(gerador):
    chamadas, codigos = gerador
    codigos.append(1)

    primeiro, segundo = await _dois_shorts()

    assert primeiro is None
    assert segundo is not None
    assert chamadas == [segundo, segundo]
