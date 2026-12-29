"""RN-81: o que se perde ao voltar a herdar ou ao apagar o preset.

Pedido → teste:
- iguais aos do preset, nada a perguntar → `test_o_palco_recem_escolhido_nao_tem_ajuste`;
- diferentes, a lista do que sai → `test_o_que_mudou_a_mao_e_dito_pelo_nome`;
- desfazer no corte uma escolha do preset também é ajuste → `test_voltar_ao_valor_do_canal_e_ajuste`;
- preset sem componentes: tudo no corte é à mão → `test_no_preset_antigo_tudo_e_a_mao`;
- quantos cortes, lives e o canal seguem o preset → `test_quem_segue_conta_cada_nivel`.
"""

from __future__ import annotations

import pytest
from app.domain.compartilhado.erros import NaoEncontrado
from app.routers import presets as rota_presets
from app.routers.errors import registrar_tratadores
from app.services import escolha_do_palco, palco_padrao, palco_por_escopo, palco_shorts
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.services.test_palco_padrao_da_live_e_do_canal_rn81 import (  # noqa: F401
    PRESETS,
    _contexto_do_render_limpo,
    banco,
)


async def _escolher(corte_id: str, preset_id: str, projeto_id: str = "p1") -> None:
    """O que a tela faz ao escolher um preset no corte (D-960)."""
    await palco_shorts.escolher_palco_padrao(corte_id, preset_id)
    await _ajustar(corte_id, PRESETS[preset_id].get("palco"), projeto_id)


async def _ajustar(corte_id: str, componentes: dict | None, projeto_id: str = "p1") -> None:
    await palco_por_escopo.gravar_com_heranca("corte", projeto_id, corte_id, "short", componentes)


async def _ajustes(corte_id: str = "c1") -> list[str]:
    return (await palco_shorts.descrever_palco_padrao(corte_id))["ajustes_a_mao"]


@pytest.mark.asyncio
async def test_o_palco_recem_escolhido_nao_tem_ajuste(banco):  # noqa: F811
    assert await _ajustes() == []
    await _escolher("c1", "canal")
    assert escolha_do_palco.ler("corte", "c1", "short")
    assert await _ajustes() == []


@pytest.mark.asyncio
async def test_o_que_mudou_a_mao_e_dito_pelo_nome(banco):  # noqa: F811
    await _escolher("c1", "canal")
    palco = PRESETS["canal"]["palco"]
    cabecalho = {**palco["cabecalho"], "nome": "Só deste corte", "mostrar_handle": False}
    await _ajustar("c1", {**palco, "contorno_short": 3, "cabecalho": cabecalho})
    assert await _ajustes() == ["nome", "@", "contorno"]


@pytest.mark.asyncio
async def test_voltar_ao_valor_do_canal_e_ajuste(banco):  # noqa: F811
    await _escolher("c1", "canal")
    # Nada fica gravado: é o valor do nível de cima.
    escolha_do_palco.gravar("corte", "c1", "short", {})
    assert "nome" in await _ajustes()


@pytest.mark.asyncio
async def test_no_preset_antigo_tudo_e_a_mao(banco):  # noqa: F811
    await palco_shorts.escolher_palco_padrao("c1", "corte")
    assert await _ajustes() == []
    await _ajustar("c1", {"contorno_short": 3})
    assert await _ajustes() == ["contorno"]


@pytest.mark.asyncio
async def test_quem_segue_conta_cada_nivel(banco):  # noqa: F811
    ninguem = {"cortes": 0, "cortes_com_ajustes": 0, "lives": 0, "canal": False}
    assert await palco_padrao.quem_segue("canal") == ninguem
    await _escolher("c1", "canal")
    await _escolher("c2", "canal")
    await _ajustar("c2", {**PRESETS["canal"]["palco"], "contorno_short": 3})
    await palco_padrao.escolher_da_live("p1", "canal")
    await palco_padrao.escolher_do_canal("canal")
    esperado = {"cortes": 2, "cortes_com_ajustes": 1, "lives": 1, "canal": True}
    assert await palco_padrao.quem_segue("canal") == esperado
    with pytest.raises(NaoEncontrado):
        await palco_padrao.quem_segue("nao-existe")


def test_a_rota_responde_e_recusa_o_que_nao_existe(banco):  # noqa: F811
    app = FastAPI()
    registrar_tratadores(app)
    app.include_router(rota_presets.router, prefix="/api/presets")
    cliente = TestClient(app)
    assert cliente.get("/api/presets/palco/live/quem-segue").json()["cortes"] == 0
    assert cliente.get("/api/presets/palco/nao-existe/quem-segue").status_code == 404
