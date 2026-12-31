"""RN-56: o bruto novo que o app não corrigiu é medido sozinho, em segundo plano.

O corte da bancada tem 100 s, curto demais para medir. Aqui ele vai até 1300 s: são 5 minutos.
"""

# O parâmetro que pede a fixture tem o nome dela.
# ruff: noqa: F401, F811

import asyncio
from types import SimpleNamespace

import pytest
import pytest_asyncio
from app.infrastructure import trechos_do_bruto
from app.models import Corte, Projeto
from app.services import conferencia_do_bruto as do_bruto
from app.services import export as export_module
from app.services import parecer_da_sincronia as parecer
from sqlalchemy import inspect
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from tests.services.test_layout_segue_o_trecho import bancada
from tests.services.test_parecer_da_sincronia_rn56 import mesa

pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def longa(mesa):
    async with mesa.b.sessoes() as db, db.begin():
        (await db.get_one(Corte, "c1")).fim_seg = 1300.0
    return mesa


def _ocupar_o_banco(monkeypatch, coluna):
    """A gravação que mexe nesta coluna do corte falha, como com o banco ocupado."""
    flush = Session.flush

    def flush_ocupado(db, *args, **kwargs):
        cortes = [o for o in db.dirty if isinstance(o, Corte)]
        if any(inspect(o).attrs[coluna].history.has_changes() for o in cortes):
            raise OperationalError("UPDATE cortes", {}, Exception("database is locked"))
        flush(db, *args, **kwargs)

    monkeypatch.setattr(Session, "flush", flush_ocupado)


async def test_o_bruto_nao_espera_a_medicao_e_a_tela_ja_mostra_medindo(longa):
    # `gerar` só volta com o bruto pronto, e a medição ainda nem começou.
    await longa.gerar()
    lido = await longa.ler()
    assert (lido["medicao"]["situacao"], lido["pode_medir"]) == ("conferindo", False)
    assert (len(longa.tarefas), longa.instantes) == (1, None)

    lido = await longa.terminar()
    assert (lido["base"], lido["medicao"]["situacao"]) == ("sem_medida", "no_tempo")
    assert longa.instantes == [20.0 * i for i in range(10)]


async def test_o_bruto_refeito_e_medido_de_novo(longa):
    await longa.gerar()
    await longa.terminar()
    await longa.gerar()
    assert (await longa.ler())["medicao"]["situacao"] == "conferindo"
    assert (await longa.terminar())["medicao"]["situacao"] == "no_tempo"


async def test_medir_nao_corrige_e_o_acerto_a_mao_tambem_e_medido(longa):
    parte = {"inicio_seg": 1000.0, "fim_seg": 1300.0, "atraso_ms": 950, "alvo": "webcam"}
    await longa.b.editar(sincronia_por_parte=[parte])
    longa.janelas = longa.janelas[:3]
    await longa.gerar(0)
    antes = trechos_do_bruto.ler_sincronia(await longa.bruto())
    lido = await longa.terminar()
    assert (lido["base"], lido["medicao"]["situacao"]) == ("a_mao", "nao_deu")
    assert trechos_do_bruto.ler_sincronia(await longa.bruto()) == antes
    assert (await longa.b.corte()).conferencia_do_bruto is None


async def test_o_corrigido_ja_tem_a_conferencia_dele_e_nao_mede_em_dobro(longa):
    await longa.gerar(700)
    assert len(longa.tarefas) == 1
    assert (await longa.b.corte()).medicao_do_bruto is None
    assert (await longa.terminar())["base"] == "corrigido"


async def test_o_curto_e_o_montado_nao_se_medem(mesa, monkeypatch):
    await mesa.gerar()  # 100 s
    assert mesa.tarefas == []
    async with mesa.b.sessoes() as db, db.begin():
        (await db.get_one(Corte, "c1")).fim_seg = 1300.0
    montado = SimpleNamespace(webcam_atrasada=[])
    monkeypatch.setattr(Projeto, "video_montado", property(lambda _p: montado))
    await mesa.gerar()
    assert mesa.tarefas == []
    assert (await mesa.b.corte()).medicao_do_bruto is None


async def test_o_bruto_antigo_continua_a_pedido(longa):
    await longa.gerar()
    longa.tarefas.pop().close()
    parecer._em_voo.clear()
    async with longa.b.sessoes() as db, db.begin():
        (await db.get_one(Corte, "c1")).medicao_do_bruto = None  # de antes da atualização
    lido = await longa.ler()
    assert (lido["medicao"], lido["pode_medir"], longa.tarefas) == (None, True, [])


async def test_a_medicao_que_nao_comeca_nao_derruba_o_bruto(longa, monkeypatch):
    def quebrar(*_a):
        raise RuntimeError("disco")

    monkeypatch.setattr(parecer, "_montar", quebrar)
    await longa.gerar()  # a bancada exige "pronto"
    assert (await longa.b.corte()).arquivo_clip_path
    assert longa.tarefas == []


async def test_brutos_em_lote_se_medem_um_de_cada_vez(mesa, monkeypatch):
    """Vale para a conferência do corrigido também: a máquina é a mesma."""
    juntos = maximo = 0

    async def medir(*_a):
        nonlocal juntos, maximo
        juntos += 1
        maximo = max(maximo, juntos)
        await asyncio.sleep(0.01)
        juntos -= 1
        return {"webcam": mesa.janelas}

    monkeypatch.setattr(do_bruto, "_medir_camadas", medir)
    async with mesa.b.sessoes() as db, db.begin():
        (await db.get_one(Corte, "c1")).fim_seg = 1300.0
        (await db.get_one(Corte, "c2")).fim_seg = 1500.0
    await mesa.gerar(700)
    mesa.monkeypatch.setattr(export_module, "preparar_remendo_da_webcam", _sem_remendo)
    await mesa.b.gerar_bruto("c2")
    assert len(mesa.tarefas) == 2
    await mesa.terminar()
    assert maximo == 1
    assert (await parecer.obter_parecer("c2"))["medicao"]["situacao"] == "no_tempo"


async def _sem_remendo(*_a):
    return None


def _falhar(*_a):
    raise RuntimeError("cv2")


async def test_dois_pedidos_ao_mesmo_tempo_medem_uma_vez(mesa):
    await mesa.gerar()
    await asyncio.gather(*(parecer.medir_o_bruto("c1") for _ in range(4)))
    assert len(mesa.tarefas) == 1
    assert (await mesa.ler())["medicao"]["situacao"] == "conferindo"


async def test_dois_pedidos_ao_mesmo_tempo_refazem_a_conferencia_uma_vez(mesa, monkeypatch):
    monkeypatch.setattr(do_bruto, "_medir_camadas", _falhar)
    await mesa.gerar(700)
    await mesa.terminar()
    await asyncio.gather(*(parecer.medir_o_bruto("c1") for _ in range(4)))
    assert len(mesa.tarefas) == 1


async def test_a_gravacao_que_falha_nao_trava_a_medicao(mesa):
    await mesa.gerar()
    await _pedir_com_o_banco_ocupado("medicao_do_bruto")
    assert mesa.tarefas == []
    assert (await mesa.ler())["pode_medir"] is True
    assert (await parecer.medir_o_bruto("c1"))["medicao"]["situacao"] == "conferindo"
    assert len(mesa.tarefas) == 1


async def test_a_gravacao_que_falha_nao_trava_a_conferencia_do_corrigido(mesa):
    """O app fechou no meio: com a marca presa, a tela diria "conferindo" para sempre."""
    await mesa.gerar(700)
    await do_bruto.marcar_como_visto("c1")
    do_bruto._em_voo.clear()
    mesa.tarefas.pop().close()
    await _pedir_com_o_banco_ocupado("conferencia_do_bruto")
    assert mesa.tarefas == []
    assert (await mesa.ler())["pode_medir"] is True
    assert (await parecer.medir_o_bruto("c1"))["medicao"]["situacao"] == "conferindo"
    assert len(mesa.tarefas) == 1


async def _pedir_com_o_banco_ocupado(coluna):
    with pytest.MonkeyPatch.context() as mp:
        _ocupar_o_banco(mp, coluna)
        with pytest.raises(OperationalError):
            await parecer.medir_o_bruto("c1")


async def test_o_corrigido_sem_a_conferencia_anotada_nao_vira_medicao(longa, monkeypatch):
    monkeypatch.setattr(do_bruto, "_anotar", _falhar)
    await longa.gerar(700)
    assert longa.tarefas == []
    assert (await longa.b.corte()).medicao_do_bruto is None
