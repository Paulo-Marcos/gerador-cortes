"""RN-61: os trechos da cadeia convivem com os que o operador pede por fora dela. Cada
corte ganha uma rodada só, e o aviso de "ficou sem trechos" some quando deixa de valer."""

import asyncio

import pytest
import pytest_asyncio
from app import database
from app.models import Corte, Projeto
from app.services import cadeia_da_analise, corte, depois_da_analise, registro_da_cadeia
from app.services.ingestao import IngestaoService
from sqlalchemy import select

from tests.services.cadeia_de_mentira import (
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


def _nos_trechos(projeto_id: str) -> bool:
    passo = cadeia_da_analise.andamento(projeto_id)
    return passo is not None and passo.etapa == "trechos"


@pytest.mark.asyncio
async def test_repetir_com_os_trechos_do_botao_ainda_saindo_nao_paga_em_dobro(banco, ias):
    async with cliente() as http:
        projeto_id = await _live_que_as_duas_ias_recusaram(ias, http)
        ias.segurar = ("claude", "CORTE-A")
        botao = await http.post(f"/api/claude/projeto/{projeto_id}/analisar?provider=claude")
        assert botao.status_code == 200, botao.text
        await esperar(lambda: ("claude", "CORTE-A") in ias.chamadas)

        assert (await http.post(f"/api/projetos/{projeto_id}/cadeia/repetir")).status_code == 202
        await esperar(lambda: _nos_trechos(projeto_id))
        ias.soltar.set()
        await esperar_o_fundo()

        assert (await _etapa(http, projeto_id, "trechos"))["situacao"] == "feita"
    assert ias.analises() == ["claude", "gemini"]
    assert ias.trechos() == UMA_RODADA_POR_CORTE


@pytest.mark.asyncio
async def test_repetir_com_o_lote_de_todos_os_cortes_rodando_nao_paga_em_dobro(
    banco, ias, monkeypatch
):
    async with cliente() as http:
        projeto_id = await _live_sem_trechos(ias, http, monkeypatch)
        ias.segurar = ("claude", "CORTE-A")
        lote = await http.post(f"/api/cortes/projeto/{projeto_id}/analisar-desvios-todos")
        assert lote.is_success, lote.text
        await esperar(lambda: ("claude", "CORTE-A") in ias.chamadas)

        assert (await http.post(f"/api/projetos/{projeto_id}/cadeia/repetir")).status_code == 202
        await esperar(lambda: _nos_trechos(projeto_id))
        ias.soltar.set()
        await esperar_o_fundo()
    assert sorted(titulo for _ia, titulo in ias.trechos()) == ["CORTE-A", "CORTE-B", "CORTE-C"]


@pytest.mark.asyncio
async def test_repetir_antes_de_o_botao_responder_e_recusado(banco, ias, monkeypatch):
    """Os cortes já estão gravados, mas o botão ainda baixa a legenda: a baixa não chegou, e
    repetir agora chamaria a mesma IA outra vez."""
    async with cliente() as http:
        projeto_id = await _live_que_as_duas_ias_recusaram(ias, http)
        extrair, liberar, baixando = (
            IngestaoService._extrair_legenda,
            asyncio.Event(),
            asyncio.Event(),
        )

        async def devagar(*args, **opcoes):
            baixando.set()
            await liberar.wait()
            return await extrair(*args, **opcoes)

        monkeypatch.setattr(IngestaoService, "_extrair_legenda", staticmethod(devagar))
        botao = asyncio.create_task(
            http.post(f"/api/claude/projeto/{projeto_id}/analisar?provider=claude")
        )
        await asyncio.wait_for(baixando.wait(), 10)
        cedo = await http.post(f"/api/projetos/{projeto_id}/cadeia/repetir")
        liberar.set()
        assert (await botao).status_code == 200
        assert cedo.status_code == 400
        assert "já está em andamento" in cedo.json()["detail"]

        await esperar_o_fundo()
        assert (await http.post(f"/api/projetos/{projeto_id}/cadeia/repetir")).status_code == 202
        await esperar_o_fundo()
    assert ias.analises() == ["claude", "gemini"]


@pytest.mark.asyncio
async def test_trechos_gerados_por_fora_tiram_o_aviso(banco, ias, monkeypatch):
    async with cliente() as http:
        projeto_id = await _live_sem_trechos(ias, http, monkeypatch)
        trechos = await _etapa(http, projeto_id, "trechos")
        assert trechos["motivo"] == "3 cortes ficaram sem trechos. resposta truncada"

        motivos = []
        for corte_id in await _ids_dos_cortes(projeto_id):
            feito = await http.post(f"/api/claude/corte/{corte_id}/gerar-trechos")
            assert feito.status_code == 200, feito.text
            motivos.append((await _etapa(http, projeto_id, "trechos"))["motivo"])
        trechos = await _etapa(http, projeto_id, "trechos")

    assert motivos == [
        "2 cortes ficaram sem trechos. resposta truncada",
        "1 corte ficou sem trechos. resposta truncada",
        "",
    ]
    assert (trechos["situacao"], trechos["pode_repetir"]) == ("feita", False)


@pytest.mark.asyncio
async def test_a_baixa_rele_a_live_que_mudou_durante_a_analise(banco, ias):
    """A sessão de quem pediu guarda a live de minutos atrás: gravar por cima dela
    ressuscitaria a pendência que outra análise já resolveu."""
    async with cliente() as http:
        projeto_id = await _live_que_as_duas_ias_recusaram(ias, http)
    async with database.AsyncSessionLocal() as db:
        # Em mãos, como na rota: solto, o SQLAlchemy o esqueceria e leria de novo.
        em_maos = await db.get(Projeto, projeto_id)
        await db.commit()
        await registro_da_cadeia.alterar(projeto_id, lambda c: c.concluir("gemini"))
        await registro_da_cadeia.dar_baixa(db, projeto_id, "claude")
    cadeia = await registro_da_cadeia.ler_da_live(projeto_id)
    assert em_maos is not None
    assert cadeia.faltam == []
