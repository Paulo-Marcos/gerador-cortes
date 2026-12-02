"""D-1145 (DIRECAO §7.11): "Pausar a fila" no pé da gaveta.

A pausa mora no portão das vagas de render (`vaga_de_render`), que corte e short
dividem desde a D-843. Pausar não interrompe quem já ocupa a vaga: o render em
curso termina. Quem ainda não começou espera o "Retomar", com o motivo na tela.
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


def test_a_fila_nasce_andando():
    assert pausa.fila_pausada() is False


def test_pausar_e_retomar_mudam_o_estado():
    assert pausa.pausar_fila() is True
    assert pausa.fila_pausada() is True
    assert pausa.retomar_fila() is False
    assert pausa.fila_pausada() is False


def test_pausada_a_vaga_nova_espera_o_retomar():
    avisos: list[str] = []
    entrou: list[str] = []

    async def _render():
        async with rr.vaga_de_render(avisos.append):
            entrou.append("render")

    async def _run():
        pausa.pausar_fila()
        tarefa = asyncio.create_task(_render())
        await asyncio.sleep(0.05)
        assert entrou == [], "com a fila pausada, nada novo começa"
        pausa.retomar_fila()
        await asyncio.wait_for(tarefa, timeout=1)

    asyncio.run(_run())
    assert entrou == ["render"]
    assert avisos == [pausa.ETAPA_DA_PAUSA]


def test_o_render_em_curso_termina_e_o_proximo_espera(monkeypatch):
    """O que já ocupa a vaga termina; o próximo pega a vaga e mesmo assim espera."""
    monkeypatch.setenv("RENDER_PIPELINE_CONCURRENCY", "1")
    ordem: list[str] = []

    async def _render(nome: str, duracao: float):
        async with rr.vaga_de_render(lambda _motivo: None):
            ordem.append(f"{nome} começou")
            await asyncio.sleep(duracao)
            ordem.append(f"{nome} terminou")

    async def _run():
        primeiro = asyncio.create_task(_render("A", 0.03))
        await asyncio.sleep(0.01)
        segundo = asyncio.create_task(_render("B", 0))
        pausa.pausar_fila()
        await asyncio.wait_for(primeiro, timeout=1)
        await asyncio.sleep(0.05)
        assert ordem == ["A começou", "A terminou"], "B não pode começar com a fila pausada"
        pausa.retomar_fila()
        await asyncio.wait_for(segundo, timeout=1)

    asyncio.run(_run())
    assert ordem == ["A começou", "A terminou", "B começou", "B terminou"]


def test_sem_pausa_a_vaga_nao_ganha_aviso_novo():
    """A pausa não muda o caminho de sempre: sem pausa, ninguém é avisado de nada."""
    avisos: list[str] = []

    async def _run():
        async with rr.vaga_de_render(avisos.append):
            pass

    asyncio.run(_run())
    assert avisos == []
