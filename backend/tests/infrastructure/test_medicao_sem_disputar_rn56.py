"""RN-56: a medição da boca roda ao lado do render, e não pode atrasá-lo."""

from pathlib import Path
from types import SimpleNamespace

import pytest
from app.infrastructure import sincronia_da_boca as boca


def test_o_ffmpeg_da_medicao_roda_abaixo_do_render(monkeypatch):
    pedidos = []

    def rodar(_cmd, **opcoes):
        pedidos.append(opcoes)
        return SimpleNamespace(stdout=b"")

    monkeypatch.setattr(boca, "_SEM_DISPUTAR_COM_O_RENDER", 0x4000)
    monkeypatch.setattr(boca.subprocess, "run", rodar)
    boca._ffmpeg(Path("bruto.mkv"), 20.0, [])
    assert [(p["creationflags"], p["timeout"]) for p in pedidos] == [(0x4000, 180)]


def test_no_windows_a_prioridade_e_a_abaixo_do_normal():
    if not hasattr(boca.subprocess, "STARTUPINFO"):
        pytest.skip("a prioridade do processo só existe no Windows")
    assert boca._SEM_DISPUTAR_COM_O_RENDER == 0x4000
