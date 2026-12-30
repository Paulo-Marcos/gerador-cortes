"""RN-56: depois do bruto corrigido, o app mede se ficou no tempo e guarda a resposta."""

# O parâmetro que pede a fixture tem o nome dela.
# ruff: noqa: F401, F811

import asyncio
import json
from unittest.mock import AsyncMock

import pytest
from app.domain.compartilhado.erros import NaoEncontrado
from app.infrastructure.render.bruto_pipeline import RemendoDaWebcam
from app.models import Corte, Projeto
from app.services import conferencia_do_bruto as do_bruto
from app.services import export as export_module
from sqlalchemy import inspect
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from tests.services.test_layout_segue_o_trecho import bancada
from tests.services.test_webcam_atrasada_a_live_toda import _da_live, _live

pytestmark = pytest.mark.asyncio

CAIXA = (0, 0, 2, 2)


class Conferidor:
    """O corte de 1000 s a 1100 s; a medição de cada janela é trocada por curvas sintéticas."""

    def __init__(self, bancada, monkeypatch):
        self.b = bancada
        self.janelas = _live(0, 1, quantas=12)
        self.instantes = None
        self.tarefas = []
        self.durante = None

        async def medir(_video, instantes, _caixas):
            self.instantes = instantes
            if self.durante:
                await self.durante()
            return {"webcam": self.janelas}

        monkeypatch.setattr(do_bruto, "AsyncSessionLocal", bancada.sessoes)
        monkeypatch.setattr(do_bruto, "probe_resolucao", AsyncMock(return_value=(1920, 1080)))
        monkeypatch.setattr(do_bruto, "_medir_camadas", medir)
        monkeypatch.setattr(
            do_bruto, "fire_and_forget", lambda coro, name: self.tarefas.append(coro)
        )
        self.monkeypatch = monkeypatch

    async def gerar(self, *atrasos):
        remendo = RemendoDaWebcam(CAIXA, atrasos) if atrasos else None
        preparar = AsyncMock(return_value=remendo)
        self.monkeypatch.setattr(export_module, "preparar_remendo_da_webcam", preparar)
        await self.b.gerar_bruto()

    async def conferir(self):
        tarefas, self.tarefas = self.tarefas, []
        await asyncio.gather(*tarefas)
        return await do_bruto.obter_conferencia("c1")

    async def gravado(self):
        return json.loads((await self.b.corte()).conferencia_do_bruto)


@pytest.fixture
def conferidor(bancada, monkeypatch):
    do_bruto._em_voo.clear()
    return Conferidor(bancada, monkeypatch)


async def test_o_bruto_nao_espera_e_a_resposta_chega_depois(conferidor):
    await conferidor.b.remover_trecho((1010.0, 1020.0))
    await conferidor.gerar(0, 700)  # só o segundo trecho saiu corrigido
    antes = await do_bruto.obter_conferencia("c1")
    # O segundo trecho começa aos 10 s do bruto.
    assert (antes["situacao"], antes["aplicado_ms"], antes["trecho_seg"]) == ("conferindo", 700, 10)
    assert antes["trecho_na_live_seg"] == 1020.0

    depois = await conferidor.conferir()
    assert (depois["situacao"], depois["visto"]) == ("no_tempo", False)
    assert abs(depois["sobra_ms"]) <= 34
    assert conferidor.instantes == [10.0, 30.0, 50.0, 70.0]


async def test_diz_quanto_ainda_parece_fora(conferidor):
    conferidor.janelas = _live(-9, 1, quantas=12)
    await conferidor.gerar(700)
    depois = await conferidor.conferir()
    assert depois["situacao"] == "fora" and abs(depois["sobra_ms"] - 300) <= 34


async def test_a_sobra_desconta_o_estado_normal_da_camera_nesta_live(conferidor):
    medida = _da_live(0)
    medida["camadas"]["webcam"]["atraso_normal_ms"] = 133
    async with conferidor.b.sessoes() as db, db.begin():
        (await db.get_one(Projeto, "p1")).sincronia_da_live = json.dumps(medida)
    conferidor.janelas = _live(-9, 1, quantas=12)
    await conferidor.gerar(700)
    assert abs((await conferidor.conferir())["sobra_ms"] - 167) <= 34


async def test_sem_fala_ou_com_erro_diz_que_nao_deu(conferidor, monkeypatch):
    conferidor.janelas = []
    await conferidor.gerar(700)
    lido = await conferidor.conferir()
    assert (lido["situacao"], lido["interrompida"]) == ("nao_deu", False)

    monkeypatch.setattr(do_bruto, "_medir_camadas", AsyncMock(side_effect=RuntimeError("cv2")))
    await conferidor.gerar(700)
    # Aqui o motivo não é a fala, e a tela não pode dizer que é.
    lido = await conferidor.conferir()
    assert (lido["situacao"], lido["interrompida"]) == ("nao_deu", True)


async def test_o_app_que_fechou_no_meio_nao_deixa_a_tela_esperando(conferidor):
    await conferidor.gerar(700)
    do_bruto._em_voo.clear()  # o que sobra depois de reabrir o app
    lido = await do_bruto.obter_conferencia("c1")
    assert (lido["situacao"], lido["interrompida"]) == ("nao_deu", True)
    conferidor.tarefas.pop().close()


async def test_bruto_sem_nada_corrigido_nao_mede_nem_avisa(conferidor):
    await conferidor.gerar()
    await conferidor.gerar(0)
    assert conferidor.tarefas == []
    assert await do_bruto.obter_conferencia("c1") is None


async def test_o_bruto_refeito_enquanto_se_media_nao_leva_a_resposta_do_outro(conferidor):
    async def refazer():
        conferidor.durante = None
        await conferidor.gerar(400)

    conferidor.durante = refazer
    await conferidor.gerar(700)
    await conferidor.conferir()
    gravado = await conferidor.gravado()
    assert (gravado["aplicado_ms"], gravado["situacao"]) == (400, "conferindo")
    # A do bruto anterior acabou, e a deste ainda roda: a tela continua esperando.
    assert (await do_bruto.obter_conferencia("c1"))["situacao"] == "conferindo"
    assert (await conferidor.conferir())["situacao"] == "no_tempo"


async def test_tocar_o_trecho_fica_marcado(conferidor):
    await conferidor.gerar(700)
    await conferidor.conferir()
    assert (await do_bruto.marcar_como_visto("c1"))["visto"] is True
    assert (await do_bruto.obter_conferencia("c1"))["visto"] is True
    # O bruto novo é outra conferência.
    await conferidor.gerar(700)
    assert (await conferidor.conferir())["visto"] is False


async def test_o_acerto_a_mao_fica_ao_lado_do_que_o_app_fez(conferidor):
    conferidor.janelas = _live(-9, 1, quantas=12)
    await conferidor.gerar(700)
    await conferidor.conferir()
    parte = {"inicio_seg": 1000.0, "fim_seg": 1100.0, "atraso_ms": 950, "alvo": "webcam"}
    await conferidor.b.editar(sincronia_por_parte=[parte])
    await conferidor.gerar(700)  # a parte cobre o corte: o automático não entra

    gravado = await conferidor.gravado()
    assert (gravado["aplicado_ms"], gravado["a_mao_ms"]) == (700, 950)
    assert abs(gravado["sobra_ms"] - 300) <= 34
    # Ele já acertou: não há o que avisar.
    assert await do_bruto.obter_conferencia("c1") is None
    assert conferidor.tarefas == []


async def test_corte_que_nao_existe(conferidor):
    with pytest.raises(NaoEncontrado):
        await do_bruto.obter_conferencia("nao-ha")


async def test_a_falha_ao_anotar_nao_derruba_o_bruto_pronto(conferidor, monkeypatch):
    def quebrar(*_a):
        raise RuntimeError("disco")

    monkeypatch.setattr(do_bruto.trechos_do_bruto, "ler_sincronia", quebrar)
    await conferidor.gerar(700)  # `gerar_bruto` da bancada exige "pronto"
    assert (await conferidor.b.corte()).arquivo_clip_path


async def test_o_banco_ocupado_ao_anotar_nao_derruba_o_bruto_nem_a_sessao(conferidor, monkeypatch):
    """O que vem depois do bruto (transcrição, cenas) usa a mesma sessão."""
    depois = []

    async def etapas(db, corte_id, *_a, **_k):
        depois.append((await db.get_one(Corte, corte_id)).id)
        await db.commit()

    def sem_banco():
        raise OperationalError("UPDATE cortes", {}, Exception("database is locked"))

    commit = AsyncSession.commit

    async def commit_ocupado(db):
        mudou = [o for o in db.dirty if isinstance(o, Corte)]
        if any(inspect(o).attrs.conferencia_do_bruto.history.has_changes() for o in mudou):
            sem_banco()
        await commit(db)

    monkeypatch.setattr(AsyncSession, "commit", commit_ocupado)
    monkeypatch.setattr(do_bruto, "AsyncSessionLocal", sem_banco)
    monkeypatch.setattr(export_module, "_etapas_derivadas", etapas)
    await conferidor.gerar(700)
    assert depois == ["c1"]
    assert (await conferidor.b.corte()).arquivo_clip_path
    assert conferidor.tarefas == []
    assert do_bruto._em_voo == set()


async def test_a_conferencia_que_acaba_durante_o_bruto_seguinte_nao_se_perde(conferidor):
    """Gerar leva minutos, com o corte lido no começo: o que vale é o que está no banco."""
    conferidor.janelas = _live(-9, 1, quantas=12)
    await conferidor.gerar(700)
    parte = {"inicio_seg": 1000.0, "fim_seg": 1100.0, "atraso_ms": 950, "alvo": "webcam"}
    await conferidor.b.editar(sincronia_por_parte=[parte])

    async def preparar(*_a, **_k):
        await conferidor.conferir()
        return RemendoDaWebcam(CAIXA, (700,))

    conferidor.monkeypatch.setattr(export_module, "preparar_remendo_da_webcam", preparar)
    await conferidor.b.gerar_bruto()

    gravado = await conferidor.gravado()
    assert (gravado["situacao"], gravado["a_mao_ms"]) == ("fora", 950)
    assert abs(gravado["sobra_ms"] - 300) <= 34


async def test_a_tela_que_pergunta_logo_apos_gravar_ja_espera_a_conferencia(
    conferidor, monkeypatch
):
    lidas = []
    sessoes = conferidor.b.sessoes

    class Gravando:
        """A sessão da anotação; a tela pergunta assim que ela grava."""

        async def __aenter__(self):
            self.db = await sessoes().__aenter__()
            return self.db

        async def __aexit__(self, *erro):
            await self.db.__aexit__(*erro)
            monkeypatch.setattr(do_bruto, "AsyncSessionLocal", sessoes)
            lidas.append(await do_bruto.obter_conferencia("c1"))

    monkeypatch.setattr(do_bruto, "AsyncSessionLocal", Gravando)
    await conferidor.gerar(700)
    assert [lido["situacao"] for lido in lidas] == ["conferindo"]
    await conferidor.conferir()


async def test_o_trecho_conta_o_quadro_que_cada_emenda_soma():
    """Com 40 emendas o arquivo passa mais de 1 s do pedido, e o toque cairia antes."""
    partes = [(1000.0 + i, 1000.5 + i) for i in range(41)]
    corrigido = [[1040.0, 1040.5]]
    ((inicio, _),) = do_bruto._listar_no_bruto(corrigido, partes, 41 * 0.53)
    assert inicio == pytest.approx(40 * 0.53)  # a soma dos pedidos diria 20,0
    assert do_bruto._achar_na_live(inicio + 0.1, partes, 41 * 0.53) == pytest.approx(1040.1)
    # O bruto que não tem a duração gravada continua com a conta de antes.
    assert do_bruto._listar_no_bruto(corrigido, partes, None) == [(20.0, 20.5)]


async def test_a_duracao_real_do_bruto_chega_a_conta(conferidor, monkeypatch):
    await conferidor.b.remover_trecho((1010.0, 1020.0))
    pedida = 90.0
    monkeypatch.setattr(
        export_module.ExportService, "_probe_duracao", AsyncMock(return_value=pedida + 0.06)
    )
    await conferidor.gerar(0, 700)
    lido = await do_bruto.obter_conferencia("c1")
    assert lido["trecho_seg"] == pytest.approx(10.03)
    assert lido["trecho_na_live_seg"] == pytest.approx(1020.0)
    await conferidor.conferir()
    assert conferidor.instantes[0] == pytest.approx(10.03)
