"""RN-51 no lote, a partir do pedido HTTP que a tela manda (#566).

Os testes do lote em `test_trava_de_capa_nos_caminhos.py` chamam o serviço direto,
e os da tela param no corpo do pedido. Aqui fica a ligação entre os dois: sem ela,
o interruptor "Publicar sem capa" ligado não teria efeito e ninguém acusaria.
"""

from __future__ import annotations

import pytest
from app.routers import shorts_lote as rota_do_lote
from app.routers.errors import registrar_tratadores
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.services.test_trava_de_capa_nos_caminhos import ambiente  # noqa: F401

CASOS = pytest.mark.parametrize(
    ("alvos", "plataforma", "registros"),
    [
        (
            ["s1", "s2"],
            "youtube_shorts",
            [("short", "s1", "youtube_shorts"), ("short", "s2", "youtube_shorts")],
        ),
        (["s1", "s2"], "tiktok", [("short", "s1", "tiktok"), ("short", "s2", "tiktok")]),
        (["corte:c1"], "tiktok_horizontal", [("corte", "c1", "tiktok_horizontal")]),
    ],
    ids=["shorts no YouTube", "shorts no TikTok", "corte no TikTok"],
)


@pytest.fixture
def cliente():
    app = FastAPI()
    app.include_router(rota_do_lote.router, prefix="/api/shorts")
    registrar_tratadores(app)
    return TestClient(app, raise_server_exceptions=False)


async def _pedir_lote(ambiente, cliente, alvos, plataforma, **escolha) -> list[dict]:  # noqa: F811
    """Manda o pedido, roda as raias e devolve os itens como a tela os lê."""
    corpo = {"alvos": alvos, "plataformas": [plataforma], "tiktok_assistido": False, **escolha}
    resposta = cliente.post("/api/shorts/lote", json=corpo)
    assert resposta.status_code == 200, resposta.text
    for raia in ambiente.raias:
        await raia
    (raia_da_plataforma,) = cliente.get("/api/shorts/lote").json()["lote"]["raias"]
    return raia_da_plataforma["itens"]


@pytest.mark.asyncio
@CASOS
async def test_interruptor_ligado_leva_todos_e_registra(
    ambiente,  # noqa: F811
    cliente,
    alvos,
    plataforma,
    registros,
):
    itens = await _pedir_lote(ambiente, cliente, alvos, plataforma, sem_capa=True)

    assert [i["estado"] for i in itens] == ["publicado"] * len(alvos)
    assert ambiente.enviados == [plataforma] * len(alvos)
    assert await ambiente.forcados() == registros


@pytest.mark.asyncio
@CASOS
async def test_sem_a_escolha_o_lote_pula_e_nao_registra(
    ambiente,  # noqa: F811
    cliente,
    alvos,
    plataforma,
    registros,
):
    itens = await _pedir_lote(ambiente, cliente, alvos, plataforma)

    assert [i["estado"] for i in itens] == ["pulado"] * len(alvos)
    assert ambiente.enviados == []
    assert await ambiente.forcados() == []
