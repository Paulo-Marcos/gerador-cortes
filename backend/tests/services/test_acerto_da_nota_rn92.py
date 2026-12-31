"""RN-92: a abertura e a marca ficam na nota, e o índice soma todas as notas abertas."""

import json
from datetime import datetime

import pytest
import pytest_asyncio
from app.domain.compartilhado.erros import NaoEncontrado, PedidoInvalido
from app.models import AvaliacaoBruto, Base, Corte, Projeto, StatusCorte
from app.services import acerto_da_nota as servico
from app.services import avaliacao_bruto
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

pytestmark = pytest.mark.asyncio

GRAVE = {"tipo": "repeticao", "gravidade": "grave", "momento": "00:30", "descricao": "x"}
LEVE = {**GRAVE, "gravidade": "leve"}


@pytest_asyncio.fixture
async def banco(monkeypatch):
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    fabrica = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(servico, "AsyncSessionLocal", fabrica)
    monkeypatch.setattr(avaliacao_bruto, "AsyncSessionLocal", fabrica)
    async with fabrica() as db:
        db.add(Projeto(id="p1", youtube_url="http://x"))
        db.add(
            Corte(
                id="c1", projeto_id="p1", numero=1, titulo_proposto="t",
                inicio_seg=0.0, fim_seg=100.0, inicio_hms="0", fim_hms="0",
                desvios=json.dumps([{"inicio_seg": 30.0, "fim_seg": 50.0}]),
            )
        )  # fmt: skip
        await db.commit()
    yield fabrica
    await engine.dispose()


async def _nota(banco, id_="a1", modelo="sonnet", dia=1, motivos=(GRAVE, LEVE)):
    async with banco() as db:
        db.add(
            AvaliacaoBruto(
                id=id_, corte_id="c1", projeto_id="p1", nota=2, modelo=modelo,
                apontamentos=json.dumps(motivos), trechos=json.dumps([[0.0, 30.0], [50.0, 100.0]]),
                criado_em=datetime(2026, 1, dia),
            )
        )  # fmt: skip
        await db.commit()


async def _mudar_corte(banco, **campos):
    async with banco() as db:
        corte = await db.get(Corte, "c1")
        for nome, valor in campos.items():
            setattr(corte, nome, valor)
        await db.commit()


async def _julgados():
    nota = await avaliacao_bruto.ultima_avaliacao("c1")
    return nota["aberta"], [(a["julgamento"], a["julgado_por"]) for a in nota["apontamentos"]]


SEM = (None, None)


async def test_nota_nunca_aberta_fica_sem_resposta_mesmo_no_corte_aprovado(banco):
    await _nota(banco)
    await _mudar_corte(banco, status=StatusCorte.APROVADO)
    assert await _julgados() == (False, [SEM, SEM])
    assert await servico.acerto_por_ia() == []


@pytest.mark.parametrize("status", [StatusCorte.APROVADO, StatusCorte.PROCESSADO])
async def test_a_deducao_vale_com_o_corte_aprovado_e_cai_quando_ele_volta_a_edicao(banco, status):
    await _nota(banco)
    await servico.registrar_abertura("a1")
    assert await _julgados() == (True, [SEM, SEM])
    await _mudar_corte(banco, status=status)
    assert await _julgados() == (True, [("nao_acertou", "app"), SEM])
    await _mudar_corte(banco, status=StatusCorte.PROPOSTO)
    assert await _julgados() == (True, [SEM, SEM])


async def test_corte_riscado_nao_responde(banco):
    await _nota(banco)
    await servico.registrar_abertura("a1")
    await _mudar_corte(banco, status=StatusCorte.REJEITADO)
    assert await _julgados() == (True, [SEM, SEM])


async def test_mexer_nos_trechos_do_ponto_conta_como_acerto(banco):
    await _nota(banco)
    await servico.registrar_abertura("a1")
    mexido = json.dumps([{"inicio_seg": 27.0, "fim_seg": 50.0}])
    await _mudar_corte(banco, status=StatusCorte.APROVADO, desvios=mexido)
    assert await _julgados() == (True, [("acertou", "app"), SEM])


async def test_a_marca_se_guarda_se_troca_e_se_desfaz(banco):
    await _nota(banco)
    assert await servico.marcar_motivo("a1", 1, "acertou") == "c1"
    assert await _julgados() == (True, [SEM, ("acertou", "operador")])
    await servico.marcar_motivo("a1", 1, "nao_acertou")
    assert (await _julgados())[1][1] == ("nao_acertou", "operador")
    await servico.marcar_motivo("a1", 1, None)
    assert (await _julgados())[1] == [SEM, SEM]


async def test_nota_ou_motivo_que_nao_existe_e_recusado(banco):
    await _nota(banco)
    with pytest.raises(NaoEncontrado):
        await servico.marcar_motivo("outra", 0, "acertou")
    with pytest.raises(PedidoInvalido):
        await servico.marcar_motivo("a1", 2, "acertou")


async def test_nota_nova_nao_apaga_o_julgamento_da_antiga(banco):
    await _nota(banco)
    await servico.marcar_motivo("a1", 0, "acertou")
    await _nota(banco, "a2", modelo="gemini-3-pro", dia=2)
    await servico.marcar_motivo("a2", 0, "nao_acertou")
    claude, gemini = await servico.acerto_por_ia()
    assert (claude["ia"], claude["acertos"], claude["casos"]) == ("claude", 1, 1)
    assert (gemini["ia"], gemini["acertos"], gemini["casos"]) == ("gemini", 0, 1)
    assert gemini["tipos"][0]["rotulo"] == "Repetição que sobrou"


async def test_marca_corrompida_no_banco_nao_derruba_a_nota(banco):
    await _nota(banco)
    async with banco() as db:
        (await db.get(AvaliacaoBruto, "a1")).marcas_do_operador = "[quebrado"
        await db.commit()
    assert await _julgados() == (False, [SEM, SEM])
