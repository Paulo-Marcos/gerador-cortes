"""A resposta da IA que cai no meio do apagar da live não deixa corte sem dono.

São duas metades: a remoção prende a escrita do banco antes de listar os cortes (RN-15), e a
resposta confere a live com os cortes já na sessão (`exigir_a_live`). Sem uma delas, sobra corte.
"""

import asyncio
import json

import pytest
import pytest_asyncio
from app import database
from app.models import Corte, Projeto, StatusProjeto
from app.services import analise
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from tests.services.cadeia_de_mentira import (
    Banco,
    IasDeMentira,
    cliente,
    esperar,
    falas,
    ligar_o_youtube,
)

_ESPERA = 0.5  # sobra para uma gravação que não encontrasse a escrita presa

_PEDIDOS = {
    "botao": ("/api/claude/projeto/live/analisar?provider=claude", None),
    "intervalo": (
        "/api/projetos/live/analisar-intervalo",
        {"inicio_hms": "00:00:00", "fim_hms": "00:14:00"},
    ),
}


@pytest.fixture
def ias(monkeypatch) -> IasDeMentira:
    de_mentira = IasDeMentira()
    de_mentira.ligar(monkeypatch)
    ligar_o_youtube(monkeypatch)
    yield de_mentira
    de_mentira.soltar.set()


@pytest_asyncio.fixture
async def banco(tmp_path, monkeypatch):
    aberto = Banco(tmp_path / "projetos.db", monkeypatch)
    await aberto.abrir()
    await aberto.gravar(
        Projeto(
            id="live",
            youtube_url="https://www.youtube.com/watch?v=pVpYFXQS5Gk",
            status=StatusProjeto.PRONTO,
            transcricao_raw=json.dumps(falas()),
            duracao_segundos=900,
        )
    )
    yield aberto
    await aberto.fechar()


async def _restaram() -> tuple[int, int]:
    async with database.AsyncSessionLocal() as db:
        lives = await db.scalar(select(func.count()).select_from(Projeto))
        cortes = await db.scalar(select(func.count()).select_from(Corte))
        return lives, cortes


@pytest.mark.asyncio
@pytest.mark.parametrize("pedido", _PEDIDOS)
async def test_resposta_que_chega_depois_de_listar_os_cortes_nao_grava(
    banco, ias, monkeypatch, pedido
):
    rota, corpo = _PEDIDOS[pedido]
    apagar = AsyncSession.delete

    async def com_a_resposta_no_meio(sessao, live):
        await apagar(sessao, live)  # os cortes que saem junto já foram listados
        ias.soltar.set()
        await asyncio.sleep(_ESPERA)

    monkeypatch.setattr(AsyncSession, "delete", com_a_resposta_no_meio)
    ias.segurar = ("claude", "analise")
    async with cliente() as http:
        no_ar = asyncio.create_task(http.post(rota, json=corpo))
        await esperar(lambda: ias.chamadas == [("claude", "analise")])
        assert (await http.delete("/api/projetos/live")).status_code == 200
        assert (await no_ar).status_code == 404

    assert await _restaram() == (0, 0)


@pytest.mark.asyncio
@pytest.mark.parametrize("pedido", _PEDIDOS)
async def test_remocao_pedida_durante_a_gravacao_espera_e_leva_os_cortes(
    banco, ias, monkeypatch, pedido
):
    rota, corpo = _PEDIDOS[pedido]
    conferir = analise.exigir_a_live
    remocoes = []

    async with cliente() as http:

        async def com_a_remocao_no_meio(db, projeto_id):
            live = await conferir(db, projeto_id)
            remocoes.append(asyncio.create_task(http.delete("/api/projetos/live")))
            await asyncio.sleep(_ESPERA)
            return live

        monkeypatch.setattr(analise, "exigir_a_live", com_a_remocao_no_meio)
        await http.post(rota, json=corpo)
        assert (await remocoes[0]).status_code == 200

    assert await _restaram() == (0, 0)
