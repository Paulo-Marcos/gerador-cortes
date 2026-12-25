"""RN-60: a passagem guarda o título da live, e ele continua lá quando o projeto sai."""

from __future__ import annotations

import pytest
from app.models import Projeto

# As fixtures vêm do teste do Limpar, e o parâmetro que as pede tem o nome delas.
# ruff: noqa: F401, F811
from tests.routers.test_limpar_preserva_as_passagens import (
    _passagem,
    _semear,
    api,
    live_pronta,
    pytestmark,
    raiz,
    sessoes,
)


async def _intitular(sessoes, titulo: str) -> None:
    async with sessoes() as db, db.begin():
        (await db.get(Projeto, "p1")).titulo_live = titulo


async def _passagens(api) -> dict[str, dict]:
    return {p["id"]: p for p in (await api.get("/api/temas/passagens")).json()["passagens"]}


@pytest.mark.asyncio
async def test_guardar_leva_o_titulo_e_remover_a_live_nao_o_tira(api, sessoes):
    await _intitular(sessoes, "Platão ao vivo")
    corpo = {"tema": "platao", "inicio_seg": 5.0, "fim_seg": 9.0}
    assert (await api.post("/api/temas/passagens-do-corte/c1", json=corpo)).status_code == 200
    antes = await _passagens(api)
    assert [p["titulo_da_live"] for p in antes.values()] == ["Platão ao vivo"]

    assert (await api.delete("/api/projetos/p1")).status_code == 200

    assert await _passagens(api) == antes


@pytest.mark.asyncio
async def test_remover_grava_o_titulo_na_que_ainda_nao_tinha(api, sessoes):
    await _intitular(sessoes, "Platão ao vivo")
    com_titulo = _passagem("b", 20.0, 25.0)
    com_titulo.titulo_da_live = "O nome de quando guardei"
    de_outra_live = _passagem("c", 1.0, 2.0, video="outrovideo1")
    await _semear(sessoes, _passagem("a", 5.0, 9.0), com_titulo, de_outra_live)

    assert (await api.delete("/api/projetos/p1")).status_code == 200

    lidas = await _passagens(api)
    assert lidas["a"]["titulo_da_live"] == "Platão ao vivo"
    assert lidas["b"]["titulo_da_live"] == "O nome de quando guardei"
    assert "titulo_da_live" not in lidas["c"]
