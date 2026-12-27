"""RN-81: quem decide se um preset de palco pode sair sem pergunta é o servidor.

Pedido → teste:
- seguido por um corte, uma live ou o canal, recusa e nada muda → `test_recusa_se_alguem_segue`;
- livre, apaga → `test_apaga_o_que_ninguem_segue`;
- corte com id de preset que não existe mais já herda, e a tela lê isso → `test_id_orfao_nao_e_escolha`.
"""

from __future__ import annotations

import asyncio

import pytest
from app.database import get_db
from app.models import Corte
from app.routers import presets as rota_presets
from app.routers.errors import registrar_tratadores
from app.services import palco_padrao, palco_shorts
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.services.test_palco_padrao_da_live_e_do_canal_rn81 import (  # noqa: F401
    _contexto_do_render_limpo,
    banco,
)


@pytest.fixture
def cliente(banco):  # noqa: F811
    async def sessao():
        async with palco_padrao.AsyncSessionLocal() as db:
            yield db
            await db.commit()

    app = FastAPI()
    registrar_tratadores(app)
    app.include_router(rota_presets.router, prefix="/api/presets")
    app.dependency_overrides[get_db] = sessao
    return TestClient(app)


def _apagar(cliente: TestClient, preset: str):
    return cliente.delete(f"/api/presets/layout/{preset}?so_se_livre=true")


SEGUIDORES = {
    "corte": lambda: palco_shorts.escolher_palco_padrao("c1", "canal"),
    "live": lambda: palco_padrao.escolher_da_live("p1", "canal"),
    "canal": lambda: palco_padrao.escolher_do_canal("canal"),
}


@pytest.mark.parametrize("nivel", SEGUIDORES)
def test_recusa_se_alguem_segue(cliente, nivel):
    asyncio.run(SEGUIDORES[nivel]())
    resposta = _apagar(cliente, "canal")
    assert (resposta.status_code, resposta.json()["codigo"]) == (400, "palco_em_uso")
    assert cliente.get("/api/presets/palco/canal/quem-segue").status_code == 200
    # Confirmado na tela, o pedido sem a condição apaga.
    assert cliente.delete("/api/presets/layout/canal").status_code == 204


def test_apaga_o_que_ninguem_segue(cliente):
    assert _apagar(cliente, "canal").status_code == 204
    assert _apagar(cliente, "canal").status_code == 404


@pytest.mark.asyncio
async def test_id_orfao_nao_e_escolha(banco):  # noqa: F811
    await palco_padrao.escolher_da_live("p1", "live")
    async with palco_padrao.AsyncSessionLocal() as db:
        (await db.get(Corte, "c1")).palco_padrao = "apagado-antes"
        await db.commit()
    lido = await palco_shorts.descrever_palco_padrao("c1")
    assert (lido["palco_padrao"], lido["herda"]["origem"]) == ("", "live")
