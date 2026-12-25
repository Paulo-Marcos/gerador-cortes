"""RN-61: o que o operador pede à IA por fora da cadeia, e ainda roda, não é pago de novo."""

import asyncio

import pytest
import pytest_asyncio
from app import database
from app.models import Corte, Projeto, StatusProjeto
from app.services import (
    cadeia_da_analise,
    corte,
    depois_da_analise,
    registro_da_cadeia,
    tasks,
    trechos_com_legenda,
)
from app.services.ingestao import IngestaoService
from sqlalchemy import select

from tests.services.cadeia_de_mentira import (
    ESPERA_SEG,
    Banco,
    IasDeMentira,
    cliente,
    criar_live,
    esperar,
    esperar_o_fundo,
    ligar_o_youtube,
)

UMA_RODADA_POR_CORTE = [("claude", "CORTE-A"), ("claude", "CORTE-B"), ("gemini", "CORTE-C")]


@pytest.fixture
def ias(monkeypatch) -> IasDeMentira:
    de_mentira = IasDeMentira()
    de_mentira.ligar(monkeypatch)
    ligar_o_youtube(monkeypatch)
    monkeypatch.setattr(depois_da_analise, "FOLGA_ENTRE_CORTES_SEG", 0)
    yield de_mentira
    de_mentira.soltar.set()


@pytest_asyncio.fixture
async def banco(tmp_path, monkeypatch):
    aberto = Banco(tmp_path / "projetos.db", monkeypatch)
    await aberto.abrir()
    yield aberto
    await aberto.fechar()


async def _etapa(http, projeto_id: str, etapa: str) -> dict:
    corpo = (await http.get(f"/api/projetos/{projeto_id}/cadeia")).json()
    return {e["etapa"]: e for e in corpo["etapas"]}[etapa] | {"pode_repetir": corpo["pode_repetir"]}


async def _live_que_as_duas_ias_recusaram(ias, http) -> str:
    ias.quebradas = {"claude": "Sessão vencida", "gemini": "Sessão vencida"}
    projeto_id = await criar_live(http)
    await esperar_o_fundo()
    ias.quebradas = {}
    ias.chamadas.clear()
    return projeto_id


async def _live_sem_trechos(ias, http, monkeypatch) -> str:
    async def falhar(*_a, **_kw):
        raise ValueError("resposta truncada")

    with monkeypatch.context() as quebrado:
        quebrado.setattr(corte.CorteService, "gerar_trechos_via_claude", staticmethod(falhar))
        projeto_id = await criar_live(http)
        await esperar_o_fundo()
    ias.chamadas.clear()
    return projeto_id


async def _ids_dos_cortes(projeto_id: str) -> list[str]:
    async with database.AsyncSessionLocal() as db:
        consulta = select(Corte.id).where(Corte.projeto_id == projeto_id).order_by(Corte.numero)
        return list((await db.execute(consulta)).scalars())


def _legenda_presa(monkeypatch) -> tuple[asyncio.Event, asyncio.Event]:
    """O download da legenda avisa que começou e só termina quando o teste liberar."""
    extrair, baixando, liberar = IngestaoService._extrair_legenda, asyncio.Event(), asyncio.Event()

    async def devagar(*args, **opcoes):
        baixando.set()
        await liberar.wait()
        return await extrair(*args, **opcoes)

    monkeypatch.setattr(IngestaoService, "_extrair_legenda", staticmethod(devagar))
    return baixando, liberar


def _nos_trechos(projeto_id: str) -> bool:
    passo = cadeia_da_analise.andamento(projeto_id)
    return passo is not None and passo.etapa == "trechos"


@pytest.mark.asyncio
async def test_repetir_com_os_trechos_de_um_corte_saindo_pelo_editor_nao_paga_em_dobro(
    banco, ias, monkeypatch
):
    async with cliente() as http:
        projeto_id = await _live_sem_trechos(ias, http, monkeypatch)
        ias.segurar = ("claude", "CORTE-A")
        do_editor = asyncio.create_task(
            http.post(
                f"/api/claude/corte/{(await _ids_dos_cortes(projeto_id))[0]}/gerar-trechos",
            )
        )
        await esperar(lambda: ("claude", "CORTE-A") in ias.chamadas)

        assert (await http.post(f"/api/projetos/{projeto_id}/cadeia/repetir")).status_code == 202
        await esperar(lambda: _nos_trechos(projeto_id))
        ias.soltar.set()
        assert (await do_editor).status_code == 200
        await esperar_o_fundo()
    assert sorted(ias.trechos()) == UMA_RODADA_POR_CORTE


@pytest.mark.asyncio
async def test_repetir_no_meio_da_reanalise_do_zero_e_recusado(banco, ias, monkeypatch):
    async with cliente() as http:
        projeto_id = await _live_que_as_duas_ias_recusaram(ias, http)
        baixando, liberar = _legenda_presa(monkeypatch)
        assert (await http.post(f"/api/projetos/{projeto_id}/reanalisar")).status_code == 200
        await asyncio.wait_for(baixando.wait(), ESPERA_SEG)
        cedo = await http.post(f"/api/projetos/{projeto_id}/cadeia/repetir")
        liberar.set()
        await esperar_o_fundo()
    assert cedo.status_code == 400, cedo.text
    assert ias.analises() == ["claude"]


@pytest.mark.asyncio
async def test_as_duas_no_meio_da_analise_de_um_intervalo_e_recusado(banco, ias, monkeypatch):
    async with cliente() as http:
        projeto_id = await _live_que_as_duas_ias_recusaram(ias, http)
        ias.segurar = ("claude", "analise")
        intervalo = asyncio.create_task(
            http.post(
                f"/api/projetos/{projeto_id}/analisar-intervalo",
                json={"inicio_hms": "00:00:00", "fim_hms": "00:10:00"},
            )
        )
        await esperar(lambda: ias.chamadas == [("claude", "analise")])
        cedo = await http.post(f"/api/projetos/{projeto_id}/cadeia")
        ias.soltar.set()
        assert (await intervalo).status_code == 200
        await esperar_o_fundo()
    assert cedo.status_code == 400, cedo.text


@pytest.mark.asyncio
async def test_cancelada_antes_de_comecar_nao_conta_os_cortes_antigos(banco, ias, monkeypatch):
    """O "Repetir" não gera trechos para o corte que já existia: o aviso não pode cobrá-los."""
    async with cliente() as http:
        projeto_id = await _live_sem_trechos(ias, http, monkeypatch)
        async with database.AsyncSessionLocal() as db, db.begin():
            (await db.get(Projeto, projeto_id)).cadeia_da_analise = ""
        async with cadeia_da_analise._vez.obter():
            assert (await http.post(f"/api/projetos/{projeto_id}/cadeia")).status_code == 202
            await esperar(lambda: cadeia_da_analise.andamento(projeto_id).etapa == "aguardando")
            (tarefa,) = tasks._background_tasks
            tarefa.cancel()
            await esperar_o_fundo()
        etapa = await _etapa(http, projeto_id, "trechos")
    assert "sem trechos" not in etapa["motivo"]
    assert etapa["pode_repetir"] is True


@pytest.mark.asyncio
async def test_repetir_enquanto_o_editor_baixa_a_legenda_nao_paga_em_dobro(banco, ias, monkeypatch):
    """A legenda sem fala é baixada antes de a IA ser chamada (RN-47): o corte já é do editor."""
    baixando, liberar = asyncio.Event(), asyncio.Event()

    async def garantir(*_a):
        baixando.set()
        await liberar.wait()

    async with cliente() as http:
        projeto_id = await _live_sem_trechos(ias, http, monkeypatch)
        monkeypatch.setattr(trechos_com_legenda, "garantir_legenda_com_fala", garantir)
        primeiro = (await _ids_dos_cortes(projeto_id))[0]
        do_editor = asyncio.create_task(http.post(f"/api/claude/corte/{primeiro}/gerar-trechos"))
        await asyncio.wait_for(baixando.wait(), ESPERA_SEG)
        assert (await http.post(f"/api/projetos/{projeto_id}/cadeia/repetir")).status_code == 202
        await esperar(lambda: _nos_trechos(projeto_id))
        await asyncio.sleep(0.2)
        antes_da_legenda = ias.trechos()
        liberar.set()
        assert (await do_editor).status_code == 200
        await esperar_o_fundo()
    assert antes_da_legenda == []
    assert sorted(ias.trechos()) == UMA_RODADA_POR_CORTE


@pytest.mark.asyncio
async def test_reanalise_e_repetir_juntos_pagam_uma_analise_so(banco, ias):
    async with cliente() as http:
        projeto_id = await _live_que_as_duas_ias_recusaram(ias, http)
        do_zero, repetir = await asyncio.gather(
            http.post(f"/api/projetos/{projeto_id}/reanalisar"),
            http.post(f"/api/projetos/{projeto_id}/cadeia/repetir"),
        )
        await esperar_o_fundo()
    assert (do_zero.status_code, repetir.status_code) == (200, 400)
    assert ias.analises() == ["claude"]


@pytest.mark.asyncio
async def test_cadeia_que_segue_sozinha_espera_o_botao_e_nao_repete_a_ia(banco, ias):
    async with cliente() as http:
        projeto_id = await _live_que_as_duas_ias_recusaram(ias, http)
        ias.segurar = ("claude", "analise")
        botao = asyncio.create_task(
            http.post(f"/api/claude/projeto/{projeto_id}/analisar?provider=claude")
        )
        await esperar(lambda: ias.chamadas == [("claude", "analise")])
        # O que a transcrição refeita dispara ao terminar.
        await registro_da_cadeia.continuar_depois_da_transcricao(projeto_id)
        await asyncio.sleep(0.2)
        com_o_botao_no_ar = ias.analises()
        ias.soltar.set()
        assert (await botao).status_code == 200
        await esperar_o_fundo()
    assert com_o_botao_no_ar == ["claude"]
    assert ias.analises() == ["claude", "gemini"]
    assert (await banco.projeto(projeto_id)).status == StatusProjeto.ANALISADO


@pytest.mark.asyncio
async def test_cancelada_antes_de_comecar_some_o_aviso_quando_os_botoes_fazem_tudo(banco, ias):
    async with cliente() as http:
        async with cadeia_da_analise._vez.obter():
            projeto_id = await criar_live(http)
            await esperar(
                lambda: (
                    (passo := cadeia_da_analise.andamento(projeto_id)) is not None
                    and passo.etapa == "aguardando"
                )
            )
            (tarefa,) = tasks._background_tasks
            tarefa.cancel()
            await esperar_o_fundo()
        for ia in ("claude", "gemini"):
            rota = f"/api/claude/projeto/{projeto_id}/analisar?provider={ia}"
            assert (await http.post(rota)).status_code == 200
            await esperar_o_fundo()
        etapa = await _etapa(http, projeto_id, "trechos")
    assert (etapa["situacao"], etapa["pode_repetir"]) == ("feita", False)
