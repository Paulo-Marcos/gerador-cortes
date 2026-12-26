"""Fechar o app não pode ficar preso na rodada do YouTube nem numa conexão do banco."""

from __future__ import annotations

import asyncio
import threading

import pytest
from app import database
from app.services import medida_28_dias
from app.services import youtube_stats as svc
from app.services.youtube_stats import YoutubeStatsService

_FOLGA_SEG = 2


@pytest.mark.asyncio
async def test_cancelado_no_meio_de_um_erro_do_banco_o_laco_termina(monkeypatch):
    """O SQLAlchemy desfaz a leitura que falhou; cancelado aí, quem sobe é o erro dele."""
    rodadas = []
    comecou = asyncio.Event()

    async def _sincronizar():
        rodadas.append(1)
        return {"status": "ok"}

    async def _erro_no_lugar_do_cancelamento():
        comecou.set()
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            raise RuntimeError("banco fora do ar") from None

    monkeypatch.setattr(YoutubeStatsService, "sincronizar", staticmethod(_sincronizar))
    monkeypatch.setattr(medida_28_dias, "medir_o_que_fechou", _erro_no_lugar_do_cancelamento)
    tarefa = asyncio.create_task(
        svc.sincronizar_periodicamente(espera_inicial_seg=0, intervalo_seg=0, timeout_seg=5)
    )
    await asyncio.wait_for(comecou.wait(), _FOLGA_SEG)
    tarefa.cancel()
    await asyncio.wait([tarefa], timeout=_FOLGA_SEG)
    terminou = tarefa.cancelled()
    # Sem a correção ela segue viva, e só um cancelamento fora da rodada a encerra.
    monkeypatch.setattr(medida_28_dias, "medir_o_que_fechou", lambda: asyncio.sleep(60))
    tarefa.cancel()

    assert terminou
    assert len(rodadas) == 1


@pytest.mark.asyncio
async def test_conexao_parada_duas_vezes_fecha_do_mesmo_jeito(tmp_path):
    """Cancelar de novo enquanto a conexão fecha pede a parada duas vezes, e a thread
    só atende a primeira: quem esperava a segunda ficava preso para sempre."""
    conexao = await database.abrir_conexao(str(tmp_path / "a.db"))
    thread_ocupada = threading.Event()
    ocupar = asyncio.create_task(conexao._execute(thread_ocupada.wait, _FOLGA_SEG))
    fechar = asyncio.create_task(conexao.close())
    await asyncio.sleep(0)

    conexao.stop()  # o SQLAlchemy desiste de esperar
    fechar.cancel()  # e o encerramento cancela o fechamento em curso
    thread_ocupada.set()
    await asyncio.wait([fechar, ocupar], timeout=_FOLGA_SEG)
    terminou = fechar.done()
    fechar.cancel()

    assert terminou


@pytest.mark.asyncio
async def test_o_banco_do_app_usa_a_conexao_que_fecha_sem_travar(tmp_path):
    async with database.engine.connect() as conexao:
        crua = (await conexao.get_raw_connection()).driver_connection
        assert crua is not None
        assert crua.stop() is not None
        assert crua.stop() is None
        assert crua._thread.daemon  # senão a thread seguraria o processo aberto
        await conexao.invalidate()
