"""D-1145: a rota da pausa da fila de render.

A gaveta lê o estado no GET; por isso a pausa sobrevive ao recarregar a página
(o estado é do backend, não da aba). Pausar e retomar devolvem o estado novo.
"""

from __future__ import annotations

import pytest
from app.routers import fila_de_render
from app.services.render import pausa_da_fila as pausa
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.fixture
def cliente():
    pausa.retomar_fila()
    app = FastAPI()
    app.include_router(fila_de_render.router, prefix="/api/fila-de-render")
    yield TestClient(app)
    pausa.retomar_fila()


def test_a_pausa_comeca_desligada(cliente):
    assert cliente.get("/api/fila-de-render/pausa").json() == {"pausada": False}


def test_pausar_fica_valendo_para_quem_le_depois(cliente):
    assert cliente.post("/api/fila-de-render/pausar").json() == {"pausada": True}
    # Uma leitura nova, como a da página recarregada, vê a fila pausada.
    assert cliente.get("/api/fila-de-render/pausa").json() == {"pausada": True}


def test_retomar_solta_a_fila(cliente):
    cliente.post("/api/fila-de-render/pausar")
    assert cliente.post("/api/fila-de-render/retomar").json() == {"pausada": False}
    assert cliente.get("/api/fila-de-render/pausa").json() == {"pausada": False}
