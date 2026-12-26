"""D-1343 (RN-75): Fire e Leitura escolhem a cor do palco limpo, dos cards e da capa."""

from __future__ import annotations

import asyncio
import contextvars
from pathlib import Path
from types import SimpleNamespace

import pytest
import pytest_asyncio
from app.core import channel_paths
from app.models import Base, Corte, Projeto
from app.services import (
    capa_tiktok,
    estilo_da_capa,
    palco_componentes,
    palco_por_escopo,
    palco_short_png,
    palco_shorts,
    youtube_palco,
)
from app.services.render.pipeline_render_config import ProjetoRenderConfig
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

NORMAL = {"fire": False, "leitura": False}
FIRE = {"fire": True, "leitura": False}
PROJETO = SimpleNamespace(id="p1")


@pytest.fixture
def canal(tmp_path: Path, monkeypatch):
    """Um canal cujo estilo de palco o teste escolhe."""
    banco = tmp_path / "settings.db"
    monkeypatch.setattr(channel_paths, "settings_db_path", lambda: banco)
    monkeypatch.setattr(channel_paths, "palco_cache_dir", lambda: tmp_path / "_palco_cache")
    monkeypatch.setattr(palco_componentes, "_identidade_do_canal", lambda: ("Canal", "@canal"))

    def com_estilo(estilo: str) -> Path:
        palco_componentes.gravar({"estilo": estilo}, db_path=banco, cache_dir=tmp_path)
        return tmp_path / "_palco_cache"

    return com_estilo


@pytest_asyncio.fixture
async def fabrica(tmp_path: Path):
    motor = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'canal.db'}")
    async with motor.begin() as conexao:
        await conexao.run_sync(Base.metadata.create_all)
    yield async_sessionmaker(motor, expire_on_commit=False)
    await motor.dispose()


def _corte(corte_id: str = "c1", is_fire=False, is_leitura=0):
    return SimpleNamespace(id=corte_id, projeto_id="p1", is_fire=is_fire, is_leitura=is_leitura)


def _no_render(*cortes):
    """O que o render de cada corte, um depois do outro na mesma tarefa, manda desenhar."""

    def rodar():
        saida = []
        for corte in cortes:
            config = ProjetoRenderConfig.preparar(PROJETO, corte)
            saida.append(
                {
                    "palco": palco_componentes.props_para_palco().get("marcas"),
                    "cards": config._estilo_das_cenas().get("marcas"),
                    "pasta": channel_paths.palco_cache_dir_do_render(),
                }
            )
        return saida

    return contextvars.copy_context().run(rodar)


@pytest.mark.parametrize(
    ("is_fire", "is_leitura", "esperado"),
    [
        (False, 0, NORMAL),
        (True, 0, FIRE),
        (False, 1, {"fire": False, "leitura": True}),
        (True, 1, {"fire": True, "leitura": True}),
    ],
)
def test_o_palco_e_os_cards_recebem_as_marcas_do_corte(canal, is_fire, is_leitura, esperado):
    canal("limpo")
    [render] = _no_render(_corte(is_fire=is_fire, is_leitura=is_leitura))
    assert (render["palco"], render["cards"]) == (esperado, esperado)


def test_cada_tipo_de_corte_tem_a_sua_pasta_de_png(canal):
    raiz = canal("limpo")
    tipos = [(False, 0), (True, 0), (False, 1), (True, 1)]
    pastas = {r["pasta"] for r in _no_render(*(_corte(f"c{i}", *t) for i, t in enumerate(tipos)))}
    assert len(pastas) == 4
    # A raiz guarda os PNGs em coral de antes: nem o corte normal pode reusá-los.
    assert raiz not in pastas


def test_o_corte_seguinte_nao_herda_a_cor_do_anterior(canal):
    canal("limpo")
    fire, normal = _no_render(_corte("c1", is_fire=True), _corte("c2"))
    assert (fire["palco"], normal["palco"]) == (FIRE, NORMAL)
    assert fire["pasta"] != normal["pasta"]


def test_o_estilo_atual_nao_muda_com_as_marcas(canal):
    raiz = canal("atual")
    [render] = _no_render(_corte(is_fire=True, is_leitura=1))
    assert render == {"palco": None, "cards": None, "pasta": raiz}


def test_o_short_sai_na_cor_do_corte_dele(canal, monkeypatch):
    canal("limpo")
    janelas = [{"x": 0, "y": 0, "w": 1080, "h": 1920}]

    async def chave(_short_id):
        return palco_short_png.chave_de("linho", janelas, palco_componentes.props_para_palco())

    monkeypatch.setattr(palco_shorts, "resolver_para_render", chave)

    def do_corte(corte):
        return contextvars.copy_context().run(
            asyncio.run, palco_por_escopo.resolver_palco_do_short("s1", corte)
        )

    assert do_corte(_corte(is_fire=True)) != do_corte(_corte())


def test_o_palco_pre_gerado_do_projeto_fica_onde_o_corte_normal_procura(canal, monkeypatch):
    canal("limpo")
    pastas = []

    async def gerar(_layout):
        pastas.append(channel_paths.palco_cache_dir_do_render())

    monkeypatch.setattr(youtube_palco, "ensure_palco_png", gerar)
    contextvars.copy_context().run(asyncio.run, palco_por_escopo.pre_gerar_do_projeto("p1", {}))
    [normal] = _no_render(_corte())
    assert pastas == [normal["pasta"]]


@pytest.mark.parametrize(("marcas", "esperado"), [(FIRE, FIRE), (None, NORMAL)])
def test_a_capa_do_tiktok_leva_as_marcas_do_corte(marcas, esperado):
    resolvido = estilo_da_capa.dominio.resolver(
        {"estilo": "limpo"}, estilo_do_palco="limpo", fundo_do_palco="linho"
    )
    assert estilo_da_capa.props_da_capa(resolvido, marcas)["marcas"] == esperado


@pytest.mark.asyncio
async def test_gerar_a_capa_do_tiktok_le_as_marcas_do_corte_no_banco(fabrica, monkeypatch):
    async with fabrica() as db, db.begin():
        db.add(Projeto(id="p1", youtube_url="u", titulo_live="Live"))
        db.add(
            Corte(
                id="c1",
                projeto_id="p1",
                numero=1,
                titulo_proposto="T",
                is_fire=True,
                inicio_hms="00:00:00",
                fim_hms="00:01:00",
                inicio_seg=0,
                fim_seg=60,
            )
        )
    monkeypatch.setattr(capa_tiktok, "AsyncSessionLocal", fabrica)
    monkeypatch.setattr(
        capa_tiktok, "identidade_do_canal_ativo", lambda: SimpleNamespace(handle="c", nome="C")
    )
    assert (await capa_tiktok._contexto("c1", exigir_video=False))["marcas"] == FIRE
