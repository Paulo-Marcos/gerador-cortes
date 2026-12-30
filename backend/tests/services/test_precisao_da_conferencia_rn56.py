"""RN-56: o que a conferência guarda e onde ela aponta seguem certos quando o bruto muda."""

# O parâmetro que pede a fixture tem o nome dela.
# ruff: noqa: F401, F811

from unittest.mock import AsyncMock

import pytest
from app.infrastructure.render.bruto_pipeline import RemendoDaWebcam
from app.services import conferencia_do_bruto as do_bruto
from app.services import export as export_module

from tests.services.test_conferencia_do_bruto_rn56 import CAIXA, bancada, conferidor
from tests.services.test_webcam_atrasada_a_live_toda import _live

pytestmark = pytest.mark.asyncio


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


async def test_a_falha_ao_gravar_nao_deixa_a_conferencia_marcada(conferidor, monkeypatch):
    def sem_banco():
        raise RuntimeError("database is locked")

    monkeypatch.setattr(do_bruto, "AsyncSessionLocal", sem_banco)
    await conferidor.gerar(700)
    assert conferidor.tarefas == []
    assert do_bruto._em_voo == set()
