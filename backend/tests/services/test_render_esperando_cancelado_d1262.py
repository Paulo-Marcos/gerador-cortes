"""D-1262: o render que espera a vez também se cancela pela fila.

Na gaveta, o render em "Esperando" tem o ⋯ "Tirar da fila", que chama o mesmo
`cancelar_job("render:<corte>")` do "Cancelar" de "Agora". Parado ainda no portão
das vagas, o `CancelledError` sai da espera e o desfecho tem de ser `cancelled`:
sem isso o render ficaria `waiting` para sempre, em voo, recusando o próximo disparo.
"""

from __future__ import annotations

import asyncio

import pytest
from app.services.cancelamento_jobs import TrabalhoEmVoo, cancelar_job
from app.services.jobs_globais import JobsGlobais
from app.services.render import pausa_da_fila as pausa
from app.services.render import remotion_render as rr
from app.services.render.render_progress import RenderProgressStore

CORTE_ID = "corte-d1262-cancelado"
JOB_ID = f"render:{CORTE_ID}"


@pytest.fixture(autouse=True)
def _fila_limpa(monkeypatch):
    rr._render_gate.limpar()
    monkeypatch.setattr(rr, "_renders_ativos", 0)
    monkeypatch.setattr(pausa, "INTERVALO_DA_ESPERA_SEG", 0.005)
    pausa.retomar_fila()
    RenderProgressStore._progress.pop(CORTE_ID, None)
    JobsGlobais.resetar()
    yield
    pausa.retomar_fila()
    rr._render_gate.limpar()
    RenderProgressStore._progress.pop(CORTE_ID, None)
    TrabalhoEmVoo._registro.pop(JOB_ID, None)
    JobsGlobais.resetar()


@pytest.fixture
def pipeline_que_nunca_comeca(monkeypatch) -> list[str]:
    """Anota se o pipeline chegou a rodar: cancelado na espera, ele não pode."""
    chamadas: list[str] = []

    async def _pipeline_falso(corte_id, **_kwargs):
        chamadas.append(corte_id)

    monkeypatch.setattr(rr, "renderizar_pipeline_otimizado", _pipeline_falso)
    return chamadas


def _job_do_render():
    return next(job for job in JobsGlobais.coletar() if job.id == JOB_ID)


def test_cancelar_o_render_que_espera_a_fila_pausada_encerra_como_cancelado(
    pipeline_que_nunca_comeca,
):
    async def _run():
        pausa.pausar_fila()
        tarefa = rr.RemotionRenderService.iniciar_render_background(CORTE_ID, filtro="bypass")
        await asyncio.sleep(0.03)
        antes = _job_do_render()

        cancelar_job(JOB_ID)
        await asyncio.gather(tarefa, return_exceptions=True)
        await asyncio.sleep(0)  # o desfecho é gravado no done-callback, na volta seguinte do loop
        return antes

    antes = asyncio.run(_run())

    assert antes.estado == "aguardando"
    assert RenderProgressStore.get(CORTE_ID).state == "cancelled"
    assert RenderProgressStore.is_running(CORTE_ID) is False
    assert _job_do_render().estado == "cancelado"
    assert pipeline_que_nunca_comeca == [], "cancelado na espera, o pipeline nem começa"
