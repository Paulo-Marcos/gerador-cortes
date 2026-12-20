"""Cancelar o bruto pela Fila alcança o worker, e gerar de novo não tropeça no anterior (D-1300).

O `_enfileirar_bruto` grava o próprio `req_`, fora do `RemotionWorkerQueue`: o job não
entrava no registro que `cancelar_owner` consulta, nenhum `cancel_` era escrito e o
ffmpeg seguia até o fim. Como o id do job se repete a cada geração, o pedido novo
ainda caía em cima do que continuava rodando.

Aqui o worker é dublê (escreve e apaga os arquivos da fila). Com o worker de verdade:
`tests/infrastructure/test_cancelar_bruto_no_worker_d1300.py`.
"""

import asyncio
import json
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace

import pytest
from app.infrastructure import worker_queue
from app.services import export as export_module
from app.services.cancelamento_jobs import TrabalhoEmVoo, cancelar_job
from app.services.export import ExportService
from app.services.tasks import fire_and_forget

from tests.services.test_gerar_bruto_d716 import Esteira

pytestmark = pytest.mark.asyncio

_ID = "c1_bruto"


class Fila:
    """A pasta da fila vista pelo teste, no papel do worker."""

    def __init__(self, raiz: Path):
        self.raiz = raiz
        self.pasta = raiz / "fila_remotion"
        self.pasta.mkdir()
        self.corte_dir = raiz / "p1" / "cortes" / "c1"
        self.corte_dir.mkdir(parents=True)

    def sinal(self, tipo: str) -> Path:
        return self.pasta / f"{tipo}_{_ID}.json"

    def escrever(self, tipo: str, **conteudo) -> None:
        self.sinal(tipo).write_text(json.dumps({"id": _ID, **conteudo}), encoding="utf-8")

    def gerar(self) -> asyncio.Task:
        """O caminho da tela: a tarefa com o dono que `bruto_do_corte` registra."""
        tarefa = fire_and_forget(
            export_module._renderizar_no_worker(
                "c1",
                Path("video.mkv"),
                self.corte_dir / "clip_raw_2.mkv",
                self.corte_dir,
                [(0.0, 1.0)],
                self.corte_dir / "DEBUG_gerar_bruto.log",
            ),
            name="gerar-bruto-c1",
        )
        TrabalhoEmVoo.registrar("bruto:c1", tarefa, owner="task:gerar-bruto-c1")
        return tarefa


@pytest.fixture
def fila(monkeypatch, tmp_path):
    monkeypatch.setattr(export_module, "projetos_dir", lambda: tmp_path)
    monkeypatch.setattr(
        export_module,
        "build_bruto_pipeline",
        lambda *, tmp_dir, **_k: SimpleNamespace(files={}, cmd=["ffmpeg"], tmp_dir=tmp_dir),
    )
    monkeypatch.setattr(export_module, "_INTERVALO_DE_CONSULTA_S", 0.02)
    monkeypatch.setattr(worker_queue, "_POLL_INTERVAL_SEC", 0.02, raising=False)
    return Fila(tmp_path)


async def _ate(condicao: Callable[[], bool], motivo: str) -> None:
    for _ in range(250):
        if condicao():
            return
        await asyncio.sleep(0.02)
    raise AssertionError(motivo)


async def test_cancelar_pela_fila_pede_ao_worker_que_pare(fila):
    tarefa = fila.gerar()
    await _ate(fila.sinal("req").exists, "o pedido não chegou à fila")

    resultado = cancelar_job("bruto:c1")

    assert fila.sinal("cancel").exists(), "ninguém mandou o worker parar o ffmpeg"
    assert resultado["jobs_worker_avisados"] == 1
    with pytest.raises(asyncio.CancelledError):
        await tarefa


async def test_bruto_terminado_nao_recebe_cancelamento(fila):
    tarefa = fila.gerar()
    await _ate(fila.sinal("req").exists, "o pedido não chegou à fila")
    fila.escrever("res", status="erro", erro="codec")
    await tarefa

    assert worker_queue.cancelar_owner("task:gerar-bruto-c1") == 0
    assert not fila.sinal("cancel").exists()


async def test_o_pedido_novo_espera_o_anterior_sair_do_worker(fila):
    """Com o velho rodando, o worker ignora o `req_` novo e o apaga ao terminar."""
    fila.escrever("ack")  # ficou do timeout, ou de um backend reiniciado

    tarefa = fila.gerar()
    await _ate(fila.sinal("cancel").exists, "o anterior não recebeu ordem de parar")
    await asyncio.sleep(0.1)
    assert not fila.sinal("req").exists(), "o pedido novo entrou por cima do anterior"

    # O worker sai: responde, e apaga o ack e o cancel.
    fila.escrever("res", status="cancelado", erro="resto do anterior")
    fila.sinal("ack").unlink()
    fila.sinal("cancel").unlink()
    await _ate(fila.sinal("req").exists, "o pedido novo não entrou depois do anterior")
    assert not fila.sinal("res").exists(), "a resposta do anterior valeria pelo pedido novo"

    fila.escrever("res", status="erro", erro="do pedido novo")
    assert (await tarefa)["mensagem"] == "FFmpeg falhou: do pedido novo"


async def test_cancel_velho_sem_worker_nao_derruba_o_pedido_novo(fila, monkeypatch):
    monkeypatch.setattr(worker_queue, "_ESPERA_PELA_PARADA_SEG", 0.1, raising=False)
    fila.escrever("cancel")

    tarefa = fila.gerar()
    await _ate(fila.sinal("req").exists, "o pedido novo não entrou")

    assert not fila.sinal("cancel").exists()
    fila.escrever("res", status="erro", erro="fim")
    await tarefa


async def test_anterior_que_nao_para_recusa_o_pedido_novo(fila, monkeypatch):
    monkeypatch.setattr(worker_queue, "_ESPERA_PELA_PARADA_SEG", 0.1, raising=False)
    fila.escrever("ack")

    erro = await asyncio.wait_for(fila.gerar(), timeout=5)

    assert erro["status"] == "erro" and "ainda não parou" in erro["mensagem"]
    assert not fila.sinal("req").exists()
    assert list(fila.corte_dir.glob("tmp_rerender_*")) == []


@pytest.fixture
def esteira(monkeypatch, tmp_path):
    return Esteira(monkeypatch, tmp_path)


@pytest.mark.parametrize(
    ("resposta", "fica"), [({"status": "cancelado"}, True), ({"status": "sucesso"}, False)]
)
async def test_o_bruto_antigo_so_sai_com_o_novo_pronto(esteira, resposta, fica):
    """Antes saía na largada: cancelar a regeração deixaria o corte sem bruto nenhum."""
    esteira.resposta = resposta
    esteira.pasta_do_corte.mkdir(parents=True)
    antigo = esteira.pasta_do_corte / "clip_raw_1.mkv"
    antigo.write_bytes(b"bom")

    await ExportService.gerar_bruto_via_worker("c1")

    assert antigo.exists() is fica
