"""D-1145 (RN-44): a pausa vale também para quem já esperava na porta do portão.

A pausa é conferida DEPOIS de pegar a vaga (`vaga_de_render`). Conferida antes, o
render que já estava preso esperando a vaga teria passado por ela antes do
"Pausar" e começaria assim que a vaga abrisse, com a fila pausada.
"""

from __future__ import annotations

import asyncio

import pytest
from app.services.render import pausa_da_fila as pausa
from app.services.render import remotion_render as rr


@pytest.fixture(autouse=True)
def _fila_solta(monkeypatch):
    rr._render_gate.limpar()
    monkeypatch.setattr(rr, "_renders_ativos", 0)
    monkeypatch.setattr(pausa, "INTERVALO_DA_ESPERA_SEG", 0.005)
    pausa.retomar_fila()
    yield
    pausa.retomar_fila()
    rr._render_gate.limpar()


def test_quem_ja_esperava_na_porta_tambem_respeita_a_pausa(monkeypatch):
    """B já está preso no portão (A ocupa a única vaga) quando o operador pausa."""
    monkeypatch.setenv("RENDER_PIPELINE_CONCURRENCY", "1")
    ordem: list[str] = []
    a_pode_sair = asyncio.Event()

    async def _render_a():
        async with rr.vaga_de_render(lambda _motivo: None):
            ordem.append("A começou")
            await a_pode_sair.wait()
        ordem.append("A terminou")

    async def _render_b():
        async with rr.vaga_de_render(lambda _motivo: None):
            ordem.append("B começou")

    async def _run():
        primeiro = asyncio.create_task(_render_a())
        await asyncio.sleep(0.01)
        segundo = asyncio.create_task(_render_b())
        await asyncio.sleep(0.01)  # B chega à porta e fica esperando a vaga de A
        pausa.pausar_fila()
        a_pode_sair.set()
        await asyncio.wait_for(primeiro, timeout=1)
        await asyncio.sleep(0.05)
        assert ordem == ["A começou", "A terminou"], "B pegou a vaga, mas a fila está pausada"
        pausa.retomar_fila()
        await asyncio.wait_for(segundo, timeout=1)

    asyncio.run(_run())
    assert ordem == ["A começou", "A terminou", "B começou"]
