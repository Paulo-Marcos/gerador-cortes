"""RN-75: o mapa pedido no editor e o "Repetir o que faltou" da cadeia valem um pedido só."""

import asyncio

import pytest
import pytest_asyncio
from app.domain.projeto.cadeia_da_analise import ASSUNTOS
from app.services import cadeia_da_analise, pedido_dos_assuntos

from tests.services.assuntos_de_mentira import IasComMapa
from tests.services.cadeia_de_mentira import (
    Banco,
    cliente,
    criar_live,
    esperar,
    esperar_o_fundo,
    ligar_o_youtube,
)


@pytest.fixture
def ias(monkeypatch) -> IasComMapa:
    de_mentira = IasComMapa()
    de_mentira.ligar(monkeypatch)
    ligar_o_youtube(monkeypatch)
    pedido_dos_assuntos._falhas.clear()
    yield de_mentira
    de_mentira.soltar_o_mapa.set()


@pytest_asyncio.fixture
async def banco(tmp_path, monkeypatch):
    aberto = Banco(tmp_path / "projetos.db", monkeypatch)
    await aberto.abrir()
    yield aberto
    await aberto.fechar()


def _na_etapa_do_mapa(projeto_id: str) -> bool:
    passo = cadeia_da_analise.andamento(projeto_id)
    return passo is not None and passo.etapa == ASSUNTOS


@pytest.mark.asyncio
async def test_repetir_com_o_pedido_do_editor_no_ar_espera_por_ele_e_nao_paga_em_dobro(banco, ias):
    ias.sem_mapa = {"claude": "Sessão vencida", "gemini": "Sem cota"}
    async with cliente() as http:
        live = await criar_live(http)
        await esperar_o_fundo()
        ias.sem_mapa = {}
        ias.pedidos_de_mapa.clear()

        ias.mapa_preso = True
        assert (await http.post(f"/api/projetos/{live}/assuntos")).status_code == 202
        await esperar(lambda: ias.pedidos_de_mapa)
        assert (await http.post(f"/api/projetos/{live}/cadeia/repetir")).is_success
        await esperar(lambda: _na_etapa_do_mapa(live))
        # Tempo para uma segunda chamada sair, se a cadeia não esperasse a primeira.
        await asyncio.sleep(0.3)
        ias.soltar_o_mapa.set()
        await esperar_o_fundo()
        mapa = (await http.get(f"/api/projetos/{live}/assuntos")).json()
    assert mapa["situacao"] == "pronto"
    assert ias.ias_do_mapa() == ["claude"]
