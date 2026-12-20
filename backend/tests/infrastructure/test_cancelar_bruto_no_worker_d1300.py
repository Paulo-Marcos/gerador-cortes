"""Cancelar e gerar o bruto de novo, com o worker Node de verdade (D-1300).

O bruto repete o id do job a cada geração (`<corte>_bruto`), e o worker guardava na
memória o desfecho do id anterior. Aqui o backend que grava os pedidos é o de verdade
(`_renderizar_no_worker`); só o ffmpeg é trocado por um Python que demora.
"""

import asyncio
import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace

import pytest
from app.services import export as export_module
from app.services.cancelamento_jobs import TrabalhoEmVoo, cancelar_job
from app.services.tasks import fire_and_forget

RENDERER = Path(__file__).resolve().parents[3] / "video-renderer"
pytestmark = [
    pytest.mark.skipif(shutil.which("node") is None, reason="node não está no PATH"),
    # O bruto roda só no Windows (`cmd /c job_bruto.bat`, ADR-0008), e só lá o worker
    # derruba a árvore inteira (`taskkill /T`); fora dele mata o filho e o neto fica.
    pytest.mark.skipif(sys.platform != "win32", reason="o bruto e o taskkill /T são do Windows"),
    pytest.mark.integration,  # sobe o worker Node de verdade (D-751)
    pytest.mark.asyncio,
]

_PRAZO_SEG = 20.0
# Neto do worker, como o ffmpeg do `job_bruto.bat`: matar só o filho não basta.
_DEMORA = (
    "import subprocess, sys\n"
    "subprocess.run([sys.executable, '-c', "
    "'import os, sys, time; open(sys.argv[1], \"w\").write(str(os.getpid())); time.sleep(60)', "
    "sys.argv[1]])\n"
)
_ENTREGA = "import sys; open(sys.argv[1], 'wb').write(b'x' * 4096)"


async def _ate(condicao: Callable[[], bool], motivo: str, prazo: float = _PRAZO_SEG) -> None:
    limite = time.monotonic() + prazo
    while time.monotonic() < limite:
        if condicao():
            return
        await asyncio.sleep(0.05)
    raise AssertionError(motivo)


def _vivo(pid: int) -> bool:
    saida = subprocess.run(
        ["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True, timeout=30
    ).stdout
    return str(pid) in saida


class Bancada:
    def __init__(self, projetos: Path):
        self.projetos = projetos
        self.fila = projetos / "fila_remotion"
        self.cmd: list[str] = []

    def corte_dir(self, corte_id: str) -> Path:
        pasta = self.projetos / "p1" / "cortes" / corte_id
        pasta.mkdir(parents=True, exist_ok=True)
        return pasta

    def sinal(self, tipo: str, corte_id: str) -> Path:
        return self.fila / f"{tipo}_{corte_id}_bruto.json"

    def gerar(self, corte_id: str, codigo: str) -> tuple[asyncio.Task, Path]:
        pasta = self.corte_dir(corte_id)
        saida = pasta / f"clip_raw_{time.monotonic_ns()}.mkv"
        self.cmd = [sys.executable, "-c", codigo, str(saida)]
        tarefa = fire_and_forget(
            export_module._renderizar_no_worker(
                corte_id, Path("v.mkv"), saida, pasta, [(0.0, 1.0)], pasta / "debug.log"
            ),
            name=f"gerar-bruto-{corte_id}",
        )
        TrabalhoEmVoo.registrar(f"bruto:{corte_id}", tarefa, owner=f"task:gerar-bruto-{corte_id}")
        return tarefa, saida


@pytest.fixture(scope="module")
def worker(tmp_path_factory):
    projetos = tmp_path_factory.mktemp("projetos")
    (projetos / "fila_remotion").mkdir()
    processo = subprocess.Popen(
        ["node", str(RENDERER / "native_worker.js")],
        cwd=str(RENDERER),
        env={**os.environ, "PROJETOS_DIR": str(projetos), "WORKER_LOG_LEVEL": "info"},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
    )
    try:
        yield projetos
    finally:
        processo.terminate()
        try:
            processo.wait(timeout=15)
        except subprocess.TimeoutExpired:
            processo.kill()


@pytest.fixture
def bancada(worker, monkeypatch):
    bancada = Bancada(worker)
    monkeypatch.setattr(export_module, "projetos_dir", lambda: worker)
    monkeypatch.setattr(export_module, "_INTERVALO_DE_CONSULTA_S", 0.1)
    monkeypatch.setattr(export_module, "_ESPERA_PELO_WORKER_S", 15)
    monkeypatch.setattr(
        export_module,
        "build_bruto_pipeline",
        lambda *, tmp_dir, **_k: SimpleNamespace(files={}, cmd=bancada.cmd, tmp_dir=tmp_dir),
    )
    return bancada


async def _cancelar(corte_id: str, tarefa: asyncio.Task) -> None:
    cancelar_job(f"bruto:{corte_id}")
    with pytest.raises(asyncio.CancelledError):
        await tarefa


async def test_cancelar_mata_o_processo_e_gerar_de_novo_na_hora_funciona(bancada):
    tarefa, marca = bancada.gerar("c1", _DEMORA)
    await _ate(lambda: marca.exists() and marca.read_text() != "", "o job não começou")
    pid = int(marca.read_text())

    await _cancelar("c1", tarefa)
    # Antes de pedir de novo: quem mata tem de ser o cancelamento, não a regeração
    # (ela também manda parar o anterior, e esconderia um cancelar que não avisa).
    await _ate(lambda: not _vivo(pid), "o processo do bruto cancelado continuou rodando", 10.0)
    segunda, saida = bancada.gerar("c1", _ENTREGA)

    assert await segunda is None, "a geração pedida logo depois do cancelamento falhou"
    assert saida.stat().st_size == 4096
    await _ate(
        lambda: not list(bancada.corte_dir("c1").glob("tmp_rerender_*")), "sobrou tmp_rerender_*"
    )


async def test_cancelado_ainda_na_fila_nao_emudece_o_seguinte(bancada):
    """O id ficava como "já respondido": o bruto seguinte rodava e a resposta não saía."""
    frente, marca = bancada.gerar("frente", _DEMORA)
    await _ate(lambda: marca.exists() and marca.read_text() != "", "o job da frente não começou")
    esperando, saida = bancada.gerar("atras", _ENTREGA)
    await _ate(bancada.sinal("req", "atras").exists, "o pedido não entrou na fila")

    await _cancelar("atras", esperando)
    await _ate(bancada.sinal("res", "atras").exists, "o worker não tirou o pedido da fila")
    assert not saida.exists()
    await _cancelar("frente", frente)
    segunda, saida = bancada.gerar("atras", _ENTREGA)

    assert await segunda is None, "o worker rodou o bruto e não respondeu"
    assert saida.exists()


async def test_cancelamento_no_ultimo_instante_nao_marca_o_seguinte(bancada):
    """Chega com o job já respondido, enquanto o worker ainda apaga a pasta temporária."""
    pasta = bancada.corte_dir("tarde")
    presa = pasta / "tmp_rerender_tarde_bruto_velha"
    presa.mkdir()
    with (presa / "part_000.mkv").open("wb"):
        primeira, _ = bancada.gerar("tarde", _ENTREGA)
        assert await primeira is None
        cancel = bancada.sinal("cancel", "tarde")
        await _ate(lambda: not bancada.sinal("ack", "tarde").exists(), "o job não terminou")
        cancel.write_text(json.dumps({"id": "tarde_bruto"}), encoding="utf-8")
        await asyncio.sleep(0.5)  # o worker vê o cancelamento com o job ainda na agenda
        assert cancel.exists()

    segunda, saida = bancada.gerar("tarde", _ENTREGA)

    assert await segunda is None, "o bruto seguinte saiu como cancelado"
    assert saida.exists()
