"""D-1343 (RN-79): a cor do corte chega ao arquivo, mesmo com dois renders juntos."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from app.core import channel_paths
from app.services import capa_tiktok, estilo_da_capa, palco_componentes, youtube_palco
from app.services.palco_por_escopo import fixar_do_corte

FIRE = {"fire": True, "leitura": False}
LEITURA = {"fire": False, "leitura": True}


@pytest.fixture
def canal_limpo(tmp_path: Path, monkeypatch):
    banco = tmp_path / "settings.db"
    monkeypatch.setattr(channel_paths, "settings_db_path", lambda: banco)
    monkeypatch.setattr(channel_paths, "palco_cache_dir", lambda: tmp_path / "_palco_cache")
    monkeypatch.setattr(palco_componentes, "_identidade_do_canal", lambda: ("Canal", "@canal"))
    palco_componentes.gravar({"estilo": "limpo"}, db_path=banco, cache_dir=tmp_path)


def _corte(corte_id: str, *, is_fire: bool = False, is_leitura: int = 0):
    return SimpleNamespace(id=corte_id, projeto_id="p1", is_fire=is_fire, is_leitura=is_leitura)


@pytest.mark.asyncio
async def test_fire_e_leitura_renderizando_juntos_saem_os_dois(canal_limpo, monkeypatch):
    """O PNG dos dois tem o mesmo nome, em pastas diferentes: um não espera o outro."""
    os_dois_gerando = asyncio.Barrier(2)

    async def gerar(destino: Path, props_path: str):
        marcas = json.loads(Path(props_path).read_text(encoding="utf-8"))["componentes"]["marcas"]
        await asyncio.wait_for(os_dois_gerando.wait(), timeout=5)
        destino.write_text(json.dumps(marcas), encoding="utf-8")
        return 0, ""

    monkeypatch.setattr(youtube_palco, "_rodar_gerador", gerar)

    async def render(corte):
        fixar_do_corte("p1", corte, "horizontal")
        return await youtube_palco.ensure_palco_png({})

    fire, leitura = await asyncio.gather(
        asyncio.create_task(render(_corte("c1", is_fire=True))),
        asyncio.create_task(render(_corte("c2", is_leitura=1))),
    )

    assert fire is not None and leitura is not None
    assert fire.name == leitura.name
    assert json.loads(fire.read_text(encoding="utf-8")) == FIRE
    assert json.loads(leitura.read_text(encoding="utf-8")) == LEITURA


@pytest.mark.asyncio
async def test_o_arquivo_da_capa_do_tiktok_sai_com_as_marcas_do_corte(tmp_path, monkeypatch):
    desenho = estilo_da_capa.dominio.resolver(
        {"estilo": "limpo"}, estilo_do_palco="limpo", fundo_do_palco="linho"
    )
    arte = tmp_path / "arte.png"
    arte.write_bytes(b"png")
    contexto = {
        "projeto_id": "p1",
        "corte_id": "c1",
        "corte": None,
        "video": tmp_path / "video.mp4",
        "thumb_dir": tmp_path,
        "selo": "@canal",
        "texto_capa": "o juro",
        "marcas": FIRE,
    }
    desenhados = []

    async def ler_contexto(_corte_id, **_):
        return contexto

    async def rasterizar(destino: Path, props: dict):
        desenhados.append(props)
        destino.write_bytes(b"png")

    async def gravar(*_, **__):
        return None

    monkeypatch.setattr(capa_tiktok, "_contexto", ler_contexto)
    monkeypatch.setattr(capa_tiktok, "_arte_existente", lambda *_: arte)
    monkeypatch.setattr(capa_tiktok, "_rasterizar", rasterizar)
    monkeypatch.setattr(capa_tiktok, "_gravar_caminho", gravar)
    monkeypatch.setattr(estilo_da_capa, "resolver_para_corte", lambda *_: desenho)

    await capa_tiktok.gerar("c1")

    assert [props["marcas"] for props in desenhados] == [FIRE]
