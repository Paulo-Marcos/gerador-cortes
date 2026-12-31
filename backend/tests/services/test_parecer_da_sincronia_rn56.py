"""RN-56: a Pós sempre sabe o que o app concluiu da sincronia, e o operador pode pedir a medida."""

# O parâmetro que pede a fixture tem o nome dela.
# ruff: noqa: F401, F811

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from app.domain.compartilhado.erros import NaoEncontrado, PedidoInvalido
from app.infrastructure import trechos_do_bruto
from app.models import Corte, Projeto
from app.services import conferencia_do_bruto as do_bruto
from app.services import parecer_da_sincronia as parecer
from app.services import sincronia_da_live as da_live
from app.services.fala_do_bruto import bruto_em_disco
from app.services.sincronia_da_live import VERSAO

from tests.services.test_conferencia_do_bruto_rn56 import Conferidor
from tests.services.test_layout_segue_o_trecho import bancada
from tests.services.test_webcam_atrasada_a_live_toda import _da_live, _live

pytestmark = pytest.mark.asyncio


class Mesa(Conferidor):
    """O mesmo corte de 1000 s a 1100 s, com o parecer ligado ao banco e à medição de mentira."""

    def __init__(self, bancada, monkeypatch):
        super().__init__(bancada, monkeypatch)
        monkeypatch.setattr(parecer, "AsyncSessionLocal", bancada.sessoes)
        monkeypatch.setattr(parecer, "probe_duracao", AsyncMock(return_value=200.0))
        monkeypatch.setattr(
            parecer, "fire_and_forget", lambda coro, name: self.tarefas.append(coro)
        )

    async def medir_a_live(self, atraso_ms=0, *, conclusiva=True, **webcam):
        medida = _da_live(atraso_ms, conclusiva=conclusiva) | {"versao": VERSAO}
        contagem = {"janelas_medidas": 160, "janelas_com_rosto": 100}
        medida["camadas"]["webcam"] |= {"atraso_normal_ms": atraso_ms} | contagem | webcam
        await self.no_projeto(sincronia_da_live=json.dumps(medida))

    async def no_projeto(self, **campos):
        async with self.b.sessoes() as db, db.begin():
            projeto = await db.get_one(Projeto, "p1")
            for nome, valor in campos.items():
                setattr(projeto, nome, valor)

    async def bruto(self):
        return bruto_em_disco((await self.b.corte()).arquivo_clip_path, "p1")

    async def ler(self):
        return await parecer.obter_parecer("c1")

    async def terminar(self):
        tarefas, self.tarefas = self.tarefas, []
        await asyncio.gather(*tarefas)
        return await self.ler()


@pytest.fixture
def mesa(bancada, monkeypatch):
    do_bruto._em_voo.clear()
    parecer._em_voo.clear()
    return Mesa(bancada, monkeypatch)


async def test_todo_bruto_sem_correcao_tem_parecer(mesa):
    assert await mesa.ler() is None  # ainda sem bruto
    await mesa.gerar()
    assert (await mesa.ler())["base"] == "sem_medida"
    for medida, base, atraso_ms in [
        ({"atraso_ms": 0}, "sem_atraso", 0),
        ({"atraso_ms": 250}, "nao_mexeu", 250),
        ({"atraso_ms": 700}, "sem_a_correcao", 700),
        ({"atraso_ms": 0, "conclusiva": False}, "sem_sinal", 0),
    ]:
        await mesa.medir_a_live(**medida)
        lido = await mesa.ler()
        assert (lido["base"], lido["atraso_ms"]) == (base, atraso_ms)
        # Ninguém mediu o bruto: nada aqui pode dizer que ele ficou no tempo.
        assert (lido["medicao"], lido["pode_medir"]) == (None, True)
    assert mesa.tarefas == []


async def test_a_live_sem_sinal_diz_por_que(mesa, monkeypatch):
    monkeypatch.setattr(da_live, "probe_resolucao", AsyncMock(return_value=(1920, 1080)))
    await mesa.gerar()
    # O recorte da webcam que a live usa hoje, em pixels.
    async with mesa.b.sessoes() as db:
        layout = da_live.obter_layout_da_live(await db.get_one(Projeto, "p1"))
    caixa = await da_live._caixa_da_webcam(layout, await mesa.bruto())
    contagem = {"janelas_medidas": 160, "janelas_com_rosto": 9}
    await mesa.medir_a_live(0, conclusiva=False, caixa=caixa, **contagem)
    falta = (await mesa.ler())["falta_de_sinal"]
    assert falta == contagem | {
        "motivo": "pouco_rosto",
        "webcam_da_live_mudou": False,
        "corte_tem_outro_lugar": False,
    }

    # O corte com a webcam noutro lugar: a live foi medida no lugar da live.
    outra = {"x": 10, "y": 20, "w": 300, "h": 200}
    await mesa.b.editar(layout_youtube={"compartilhada": {"crop_facecam": outra}})
    falta = (await mesa.ler())["falta_de_sinal"]
    assert (falta["corte_tem_outro_lugar"], falta["webcam_da_live_mudou"]) == (True, False)

    # Corrigido no padrão da live: o próximo bruto mede a live de novo.
    padrao = json.dumps({"compartilhada": {"crop_facecam": outra}})
    await mesa.no_projeto(layout_youtube_padrao=padrao)
    falta = (await mesa.ler())["falta_de_sinal"]
    assert (falta["corte_tem_outro_lugar"], falta["webcam_da_live_mudou"]) == (False, True)


async def test_o_bruto_curto_nao_oferece_a_medicao_que_nunca_daria_certo(mesa):
    await mesa.gerar()
    assert (await mesa.ler())["curto_para_medir"] is False
    async with mesa.b.sessoes() as db, db.begin():
        (await db.get_one(Corte, "c1")).duracao_clip_seg = 179.0
    lido = await mesa.ler()
    assert (lido["curto_para_medir"], lido["pode_medir"]) == (True, False)


async def test_a_medicao_que_nao_deu_pode_ser_refeita_com_a_webcam_noutro_lugar(mesa):
    await mesa.gerar()
    mesa.janelas = _live(0, 1, quantas=3)
    await parecer.medir_o_bruto("c1")
    lido = (await mesa.terminar())["medicao"]
    assert (lido["situacao"], lido["janelas_com_rosto"], lido["janelas_medidas"]) == (
        "nao_deu",
        3,
        10,
    )
    outra = {"x": 10, "y": 20, "w": 300, "h": 200}
    await mesa.b.editar(layout_youtube={"compartilhada": {"crop_facecam": outra}})
    lido = await mesa.ler()
    assert (lido["medicao"], lido["pode_medir"]) == (None, True)


async def test_o_degrau_fora_do_corte_nao_conta(mesa):
    await mesa.gerar()
    fora = {"inicio_seg": 5000.0, "fim_seg": 6000.0, "atraso_ms": 700}
    await mesa.medir_a_live(0, degraus=[fora])
    assert (await mesa.ler())["base"] == "sem_atraso"
    await mesa.medir_a_live(0, degraus=[fora | {"inicio_seg": 1050.0}])
    # Só o fim do corte está fora, e o próximo bruto divide o trecho ali.
    assert (await mesa.ler())["base"] == "sem_a_correcao"


async def test_o_corrigido_traz_a_conferencia_mesmo_depois_de_vista(mesa):
    await mesa.gerar(700)
    lido = await mesa.ler()
    assert (lido["base"], lido["medicao"]["situacao"]) == ("corrigido", "conferindo")
    await mesa.terminar()
    await do_bruto.marcar_como_visto("c1")
    lido = await mesa.ler()
    assert (lido["atraso_ms"], lido["medicao"]["situacao"]) == (700, "no_tempo")
    assert lido["pode_medir"] is False


async def test_o_bruto_antigo_tem_parecer_sem_refazer(mesa):
    await mesa.gerar()
    registro = trechos_do_bruto.arquivo_do_registro(await mesa.bruto())
    registro.unlink()
    lido = await mesa.ler()
    assert (lido["base"], lido["atraso_ms"], lido["trecho_na_live_seg"]) == ("antigo", 0, None)
    # A live já medida diz se refazer corrige alguma coisa.
    await mesa.medir_a_live(700)
    assert (await mesa.ler())["atraso_ms"] == 700


async def test_o_acerto_a_mao_vale_so_no_bruto_que_o_traz(mesa):
    await mesa.medir_a_live(700)
    await mesa.gerar()
    parte = {"inicio_seg": 1000.0, "fim_seg": 1100.0, "atraso_ms": 950, "alvo": "webcam"}
    await mesa.b.editar(sincronia_por_parte=[parte])
    lido = await mesa.ler()
    assert (lido["base"], lido["pode_medir"]) == ("a_mao_pendente", False)

    bruto = await mesa.bruto()
    trechos_do_bruto.gravar(
        bruto, [(1000.0, 1100.0)], 0, trechos_do_bruto.SincroniaAplicada([parte], [])
    )
    assert (await mesa.ler())["base"] == "a_mao"


async def test_deixar_como_esta_nao_promete_correcao(mesa):
    await mesa.gerar()
    await mesa.medir_a_live(700)
    assert (await mesa.ler())["base"] == "sem_a_correcao"

    async def deixar(fim_seg):
        parte = {"inicio_seg": 1000.0, "fim_seg": fim_seg, "atraso_ms": 0, "alvo": "webcam"}
        await mesa.b.editar(sincronia_por_parte=[parte])
        lido = await mesa.ler()
        return lido["base"], lido["atraso_ms"]

    # A parte zerada vence a automática (RN-64): refazer o bruto daria o mesmo vídeo.
    assert await deixar(1100.0) == ("a_mao", 0)
    # Fora dela, o próximo bruto ainda corrige.
    assert await deixar(1050.0) == ("sem_a_correcao", 700)


async def test_o_corrigido_que_nao_diz_quanto_tambem_se_mede_de_novo(mesa):
    await mesa.gerar()
    trecho = [(1000.0, 1100.0)]
    antigo = trechos_do_bruto.SincroniaAplicada([], [[1000.0, 1100.0]])
    trechos_do_bruto.gravar(await mesa.bruto(), trecho, 0, antigo)
    await parecer.medir_o_bruto("c1")
    parecer._em_voo.clear()
    mesa.tarefas.pop().close()
    lido = await mesa.ler()
    assert (lido["base"], lido["atraso_ms"], lido["pode_medir"]) == ("corrigido", 0, True)
    lido = await parecer.medir_o_bruto("c1")
    assert (lido["medicao"]["situacao"], len(mesa.tarefas)) == ("conferindo", 1)


async def test_o_video_montado_diz_o_atraso_da_passagem_e_nao_mede(mesa, monkeypatch):
    await mesa.gerar()
    montado = SimpleNamespace(webcam_atrasada=[(900.0, 1050.0, 700), (2000.0, 2100.0, 900)])
    monkeypatch.setattr(Projeto, "video_montado", property(lambda _p: montado))
    lido = await mesa.ler()
    assert (lido["base"], lido["atraso_ms"], lido["pode_medir"]) == ("montado", 700, False)


@pytest.mark.parametrize(("lag", "situacao"), [(0, "no_tempo"), (-9, "fora"), (None, "nao_deu")])
async def test_medir_a_pedido_olha_o_bruto_inteiro_e_guarda(mesa, lag, situacao):
    await mesa.gerar()
    mesa.janelas = _live(lag, 1, quantas=12)
    pedido = await parecer.medir_o_bruto("c1")
    assert (pedido["medicao"]["situacao"], pedido["pode_medir"]) == ("conferindo", False)
    # O segundo clique não mede em dobro.
    await parecer.medir_o_bruto("c1")
    assert len(mesa.tarefas) == 1

    lido = await mesa.terminar()
    assert mesa.instantes == [20.0 * i for i in range(10)]
    assert (lido["medicao"]["situacao"], lido["medicao"]["interrompida"]) == (situacao, False)
    # Medir o mesmo arquivo de novo daria o mesmo.
    assert lido["pode_medir"] is False


async def test_a_medicao_que_falha_ou_para_no_meio_pode_ser_refeita(mesa, monkeypatch):
    await mesa.gerar()
    await parecer.medir_o_bruto("c1")
    parecer._em_voo.clear()  # o que sobra depois de reabrir o app
    lido = await mesa.ler()
    assert (lido["medicao"]["situacao"], lido["medicao"]["interrompida"]) == ("nao_deu", True)
    mesa.tarefas.pop().close()

    monkeypatch.setattr(do_bruto, "_medir_camadas", AsyncMock(side_effect=RuntimeError("cv2")))
    assert lido["pode_medir"] is True
    await parecer.medir_o_bruto("c1")
    lido = await mesa.terminar()
    assert (lido["medicao"]["interrompida"], lido["pode_medir"]) == (True, True)


async def test_medir_de_novo_a_conferencia_que_parou_no_meio(mesa):
    await mesa.gerar(700)
    do_bruto._em_voo.clear()
    mesa.tarefas.pop().close()
    assert (await mesa.ler())["medicao"]["interrompida"] is True
    lido = await parecer.medir_o_bruto("c1")
    assert lido["medicao"]["situacao"] == "conferindo"
    lido = await mesa.terminar()
    # É a mesma conferência: o que o app corrigiu e o aviso da Pós seguem juntos.
    assert (lido["atraso_ms"], lido["medicao"]["situacao"]) == (700, "no_tempo")
    assert (await do_bruto.obter_conferencia("c1"))["situacao"] == "no_tempo"


async def test_o_bruto_novo_nao_herda_a_medicao_do_anterior(mesa):
    await mesa.gerar()

    async def refazer():
        mesa.durante = None
        await mesa.gerar()

    mesa.durante = refazer
    await parecer.medir_o_bruto("c1")
    assert (await mesa.terminar())["medicao"] is None


async def test_sem_bruto_ou_sem_corte_nao_ha_o_que_medir(mesa):
    with pytest.raises(NaoEncontrado):
        await parecer.obter_parecer("nao-ha")
    with pytest.raises(PedidoInvalido):
        await parecer.medir_o_bruto("c1")


async def test_sem_medida_o_trecho_para_ouvir_e_o_de_mais_fala(mesa):
    await mesa.gerar()
    assert parecer._achar_a_fala_mais_longa([]) == 0.0
    falas = [{"start": 3, "end": 5}, {"start": 8, "end": 20}, {"start": 30, "end": 31}]
    assert parecer._achar_a_fala_mais_longa(falas) == 8.0
    assert (await mesa.ler())["trecho_na_live_seg"] == 1000.0
