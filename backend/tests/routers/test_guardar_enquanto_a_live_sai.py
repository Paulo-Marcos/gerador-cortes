"""RN-15: guardar uma passagem no instante em que a live sai não deixa passagem sem vídeo.

A brecha ficava entre a última leitura das passagens e a remoção. Aqui o pedido de guardar
chega exatamente nela.
"""

from __future__ import annotations

import asyncio

import pytest
from app.infrastructure import video_da_passagem
from app.models import Projeto
from app.services.media_retention import MediaRetentionService
from app.services.projeto import ProjetoService

# As fixtures vêm do teste do Limpar, e o parâmetro que as pede tem o nome delas.
# ruff: noqa: F401, F811
from tests.routers.test_limpar_preserva_as_passagens import (
    _VIDEO,
    _limpar,
    _passagem,
    _semear,
    api,
    live_pronta,
    pytestmark,
    raiz,
    sessoes,
)

_ESPERA = 0.4  # sobra para um "guardar" que não encontrasse a escrita presa


def _guardar(api):
    corpo = {"tema": "platao", "inicio_seg": 30.0, "fim_seg": 40.0}
    return api.post("/api/temas/passagens-do-corte/c1", json=corpo)


async def _guardadas(api) -> set[str]:
    lidas = (await api.get("/api/temas/passagens")).json()["passagens"]
    return {f"{p['inicio_seg']:g}" for p in lidas}


@pytest.mark.asyncio
@pytest.mark.parametrize("ja_havia", [True, False])
async def test_guardar_durante_a_remocao_e_recusado_em_vez_de_perder_o_video(
    api, sessoes, raiz, monkeypatch, ja_havia
):
    if ja_havia:
        await _semear(sessoes, _passagem("a", 5.0, 9.0))
    pedidos = []
    apagar = ProjetoService.deletar_projeto

    async def com_um_guardar_no_meio(projeto_id, db):
        pedidos.append(asyncio.create_task(_guardar(api)))
        await asyncio.sleep(_ESPERA)
        return await apagar(projeto_id, db)

    monkeypatch.setattr(ProjetoService, "deletar_projeto", staticmethod(com_um_guardar_no_meio))

    assert (await api.delete("/api/projetos/p1")).status_code == 200

    assert (await pedidos[0]).status_code == 404
    assert await _guardadas(api) == ({"5"} if ja_havia else set())


@pytest.mark.asyncio
async def test_guardar_durante_a_limpeza_espera_ela_terminar(api, sessoes, raiz, monkeypatch):
    await _semear(sessoes, _passagem("a", 5.0, 9.0))
    laco = asyncio.get_running_loop()
    pedidos, entrou_no_meio = [], []
    apagar = MediaRetentionService.limpar_projeto

    def com_um_guardar_no_meio(*args, **kwargs):
        pedidos.append(asyncio.run_coroutine_threadsafe(_guardar(api), laco))
        try:
            pedidos[0].result(timeout=_ESPERA)
            entrou_no_meio.append(True)
        except TimeoutError:
            pass
        return apagar(*args, **kwargs)

    monkeypatch.setattr(MediaRetentionService, "limpar_projeto", com_um_guardar_no_meio)

    resposta = (await _limpar(api)).json()

    # O que a limpeza conta é o que havia quando ela apagou: nada entrou sem ela ver.
    assert not entrou_no_meio
    assert (resposta["passagens_com_video"], resposta["passagens_sem_video"]) == (1, 0)
    assert (await asyncio.wrap_future(pedidos[0])).status_code == 200


@pytest.mark.asyncio
async def test_guardar_durante_a_copia_nao_espera_e_ganha_video(api, sessoes, raiz, monkeypatch):
    await _semear(sessoes, _passagem("a", 5.0, 9.0))
    copiar = video_da_passagem.copiar
    respostas = []

    async def com_um_guardar_no_meio(*args):
        if not respostas:
            respostas.append(await asyncio.wait_for(_guardar(api), timeout=2))
        return await copiar(*args)

    monkeypatch.setattr(video_da_passagem, "copiar", com_um_guardar_no_meio)

    assert (await api.delete("/api/projetos/p1")).status_code == 200

    assert respostas[0].status_code == 200
    assert video_da_passagem.caminho(_VIDEO, 30.0, 40.0).is_file()
    async with sessoes() as db:
        assert await db.get(Projeto, "p1") is None
