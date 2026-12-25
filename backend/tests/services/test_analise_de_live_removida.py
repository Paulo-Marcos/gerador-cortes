"""A live removida, ou reiniciada, enquanto a IA ainda responde a análise dela."""

import asyncio
import json
import logging
import sqlite3
from contextlib import closing

import pytest
import pytest_asyncio
from app import database
from app.domain.compartilhado.erros import NaoEncontrado
from app.models import Corte, CorteSnapshot, Projeto, StatusProjeto
from app.services.ciclo_de_vida import exigir_a_live
from sqlalchemy import func, select

from tests.services.cadeia_de_mentira import (
    CORTES,
    Banco,
    IasDeMentira,
    cliente,
    criar_live,
    esperar,
    esperar_o_fundo,
    falas,
    ligar_o_youtube,
)

_IAS = ["claude", "gemini"]
_NAO_EXISTE_MAIS = "A live foi removida enquanto a IA respondia"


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
    yield aberto
    await aberto.fechar()


async def _gravar_a_live(banco) -> str:
    await banco.gravar(
        Projeto(
            id="live",
            youtube_url="https://www.youtube.com/watch?v=pVpYFXQS5Gk",
            status=StatusProjeto.PRONTO,
            transcricao_raw=json.dumps(falas()),
            duracao_segundos=900,
        )
    )
    return "live"


async def _quantos(modelo) -> int:
    async with database.AsyncSessionLocal() as db:
        return await db.scalar(select(func.count()).select_from(modelo))


async def _conferir_que_nada_ficou(snapshots_de_antes: int = 0) -> None:
    assert (await _quantos(Corte), await _quantos(CorteSnapshot)) == (0, snapshots_de_antes)


async def _pedir_e_esperar_a_ia(http, ias, ia: str, rota: str, **pedido) -> asyncio.Task:
    """O pedido fica no ar, com a IA presa no meio da resposta."""
    ias.segurar = (ia, "analise")
    no_ar = asyncio.create_task(http.post(rota, **pedido))
    await esperar(lambda: (ia, "analise") in ias.chamadas)
    return no_ar


async def _remover(http, projeto_id: str) -> None:
    assert (await http.delete(f"/api/projetos/{projeto_id}")).status_code == 200


# ─── removida ─────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
@pytest.mark.parametrize("ia", _IAS)
async def test_botao_de_uma_ia_nao_grava_na_live_removida(banco, ias, ia):
    live = await _gravar_a_live(banco)
    async with cliente() as http:
        rota = f"/api/claude/projeto/{live}/analisar?provider={ia}"
        no_ar = await _pedir_e_esperar_a_ia(http, ias, ia, rota)
        await _remover(http, live)
        ias.soltar.set()
        resposta = await no_ar

    assert resposta.status_code == 404, resposta.text
    assert _NAO_EXISTE_MAIS in resposta.json()["detail"]
    await _conferir_que_nada_ficou()


@pytest.mark.asyncio
async def test_analise_de_intervalo_nao_grava_na_live_removida(banco, ias):
    live = await _gravar_a_live(banco)
    async with cliente() as http:
        no_ar = await _pedir_e_esperar_a_ia(
            http,
            ias,
            "claude",
            f"/api/projetos/{live}/analisar-intervalo",
            json={"inicio_hms": "00:00:00", "fim_hms": "00:14:00"},
        )
        await _remover(http, live)
        ias.soltar.set()
        resposta = await no_ar

    assert resposta.status_code == 404, resposta.text
    assert _NAO_EXISTE_MAIS in resposta.json()["detail"]
    await _conferir_que_nada_ficou()


@pytest.mark.asyncio
@pytest.mark.parametrize("ia", _IAS)
async def test_cadeia_automatica_para_na_live_removida_e_diz_o_motivo(banco, ias, ia, caplog):
    ias.segurar = (ia, "analise")
    async with cliente() as http:
        live = await criar_live(http)
        await esperar(lambda: ias.chamadas[-1:] == [(ia, "analise")])
        await _remover(http, live)
        # A proposta congelada da IA anterior é telemetria: sobrevive à remoção.
        de_antes = await _quantos(CorteSnapshot)
        with caplog.at_level(logging.WARNING):
            ias.soltar.set()
            await esperar_o_fundo()

    assert ias.chamadas[-1] == (ia, "analise"), "nenhuma IA é paga depois da remoção"
    assert _NAO_EXISTE_MAIS in caplog.text
    await _conferir_que_nada_ficou(de_antes)


@pytest.mark.asyncio
async def test_reanalise_do_zero_nao_grava_na_live_removida(banco, ias, caplog):
    live = await _gravar_a_live(banco)
    ias.segurar = ("claude", "analise")
    async with cliente() as http:
        assert (await http.post(f"/api/projetos/{live}/reanalisar")).status_code == 200
        await esperar(lambda: ias.chamadas == [("claude", "analise")])
        await _remover(http, live)
        with caplog.at_level(logging.WARNING):
            ias.soltar.set()
            await esperar_o_fundo()

    assert _NAO_EXISTE_MAIS in caplog.text
    await _conferir_que_nada_ficou()


@pytest.mark.asyncio
async def test_a_conferencia_rele_a_live_ja_carregada_na_sessao(banco):
    live = await _gravar_a_live(banco)
    async with database.AsyncSessionLocal() as db:
        em_maos = await db.get(Projeto, live)
        async with database.AsyncSessionLocal() as outra, outra.begin():
            await outra.delete(await outra.get(Projeto, live))
        with pytest.raises(NaoEncontrado, match=_NAO_EXISTE_MAIS):
            await exigir_a_live(db, live)
    assert em_maos is not None


@pytest.mark.asyncio
async def test_entre_a_conferencia_e_o_commit_a_live_nao_pode_ser_removida(banco):
    live = await _gravar_a_live(banco)
    async with database.AsyncSessionLocal() as db:
        db.add(Corte(id="c1", projeto_id=live, numero=1))
        await exigir_a_live(db, live)
        with (
            closing(sqlite3.connect(banco.arquivo, timeout=0)) as outra,
            pytest.raises(sqlite3.OperationalError, match="locked"),
        ):
            outra.execute("DELETE FROM projetos")


# ─── reiniciada ───────────────────────────────────────────────────────────────


@pytest.mark.asyncio
@pytest.mark.parametrize("ia", _IAS)
@pytest.mark.parametrize("pedido", ["reanalisar", "reiniciar"])
async def test_reiniciar_a_live_no_meio_do_botao_e_recusado(banco, ias, ia, pedido):
    live = await _gravar_a_live(banco)
    async with cliente() as http:
        rota = f"/api/claude/projeto/{live}/analisar?provider={ia}"
        no_ar = await _pedir_e_esperar_a_ia(http, ias, ia, rota)
        recusa = await http.post(f"/api/projetos/{live}/{pedido}")
        ias.soltar.set()
        assert (await no_ar).status_code == 200
        await esperar_o_fundo()

    assert recusa.status_code == 400, recusa.text
    assert ias.analises() == [ia]
    assert list(await banco.cortes(live)) == [titulo for titulo, _, _ in CORTES[ia]]


@pytest.mark.asyncio
@pytest.mark.parametrize("ia", _IAS)
@pytest.mark.parametrize("pedido", ["reanalisar", "reiniciar"])
async def test_reiniciar_a_live_no_meio_da_cadeia_e_recusado(banco, ias, ia, pedido):
    ias.segurar = (ia, "analise")
    async with cliente() as http:
        live = await criar_live(http)
        await esperar(lambda: ias.chamadas[-1:] == [(ia, "analise")])
        recusa = await http.post(f"/api/projetos/{live}/{pedido}")
        ias.soltar.set()
        await esperar_o_fundo()

    assert recusa.status_code == 400, recusa.text
    assert ias.analises() == _IAS
    assert list(await banco.cortes(live)) == ["CORTE-A", "CORTE-B", "CORTE-C"]
