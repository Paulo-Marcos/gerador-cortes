"""D-1262 (DIRECAO §7.11): o render que espera a vez não é render rodando.

Até a D-1145, o render de corte segurado no portão das vagas (`vaga_de_render`),
seja pela vaga ocupada, pela RAM apertada ou pela fila pausada, seguia `running`
no `RenderProgressStore`. A etapa explicava a espera, mas a fila global o
publicava como "rodando" e a gaveta o punha em "Agora". Agora a espera tem
estado próprio, do store até o job da fila.
"""

from __future__ import annotations

import asyncio

import pytest
from app.services import linha_do_tempo
from app.services.jobs_globais import JobsGlobais
from app.services.render import pausa_da_fila as pausa
from app.services.render import remotion_render as rr
from app.services.render.render_progress import RenderProgressStore

CORTE_ID = "corte-d1262"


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
    JobsGlobais.resetar()


def _job_do_render():
    return next(job for job in JobsGlobais.coletar() if job.id == f"render:{CORTE_ID}")


def test_esperar_poe_o_render_em_espera_com_o_motivo():
    RenderProgressStore.start(CORTE_ID)

    RenderProgressStore.esperar(CORTE_ID, pausa.ETAPA_DA_PAUSA)

    progresso = RenderProgressStore.get(CORTE_ID).to_dict()
    assert progresso["state"] == "waiting"
    assert progresso["stage"] == pausa.ETAPA_DA_PAUSA


def test_o_render_em_espera_segue_em_voo():
    """Esperar não libera o corte: o segundo clique continua recusado e o editor segue lendo."""
    RenderProgressStore.start(CORTE_ID)
    RenderProgressStore.esperar(CORTE_ID, "Aguardando vez na fila de render")

    assert RenderProgressStore.is_running(CORTE_ID) is True
    assert RenderProgressStore.get(CORTE_ID).to_dict()["running"] is True


def test_o_primeiro_avanco_tira_da_espera_sem_zerar_o_relogio():
    RenderProgressStore.start(CORTE_ID)
    disparado_em = RenderProgressStore.get(CORTE_ID).started_at
    RenderProgressStore.esperar(CORTE_ID, "Aguardando vez na fila de render")

    RenderProgressStore.update(CORTE_ID, 5, "Grade")

    progresso = RenderProgressStore.get(CORTE_ID)
    assert progresso.state == "running"
    assert progresso.stage == "Grade"
    assert progresso.started_at == disparado_em


def test_a_fila_global_publica_o_render_em_espera_como_aguardando():
    RenderProgressStore.start(CORTE_ID)
    RenderProgressStore.esperar(CORTE_ID, pausa.ETAPA_DA_PAUSA)

    job = _job_do_render()

    assert job.estado == "aguardando"
    assert job.etapa == pausa.ETAPA_DA_PAUSA
    assert job.ativo is True


@pytest.fixture
def liberar(monkeypatch) -> asyncio.Event:
    """O pipeline falso roda até o teste soltar este sinal."""
    sinal = asyncio.Event()

    async def _pipeline_falso(_corte_id, **_kwargs):
        await sinal.wait()

    # O render também anota os marcos dele no banco, que não é assunto destes testes: com o
    # disco ocupado, a gravação sozinha passava do segundo que eles dão para a fila andar.
    async def _sem_banco(*_marco):
        return None

    monkeypatch.setattr(rr, "renderizar_pipeline_otimizado", _pipeline_falso)
    monkeypatch.setattr(linha_do_tempo, "registrar_marco", _sem_banco)
    return sinal


def _disparar_render() -> asyncio.Task:
    return rr.RemotionRenderService.iniciar_render_background(CORTE_ID, filtro="bypass")


def test_render_segurado_pela_fila_pausada_fica_aguardando_ate_retomar(liberar):
    async def _run():
        pausa.pausar_fila()
        tarefa = _disparar_render()
        await asyncio.sleep(0.03)
        segurado = _job_do_render()

        pausa.retomar_fila()
        await asyncio.sleep(0.03)
        em_curso = _job_do_render()

        liberar.set()
        await asyncio.wait_for(tarefa, timeout=1)
        return segurado, em_curso

    segurado, em_curso = asyncio.run(_run())
    assert (segurado.estado, segurado.etapa) == ("aguardando", pausa.ETAPA_DA_PAUSA)
    assert em_curso.estado == "rodando"
    assert em_curso.etapa == "Iniciando render final", "ao pegar a vaga, a etapa da espera sai"


def test_render_sem_vaga_fica_aguardando_a_vez(monkeypatch, liberar):
    monkeypatch.setenv("RENDER_PIPELINE_CONCURRENCY", "1")

    async def _run():
        ocupada = asyncio.Event()

        async def _quem_ocupa_a_vaga():
            async with rr.vaga_de_render(lambda _motivo: None):
                ocupada.set()
                await liberar.wait()

        ocupante = asyncio.create_task(_quem_ocupa_a_vaga())
        await ocupada.wait()
        tarefa = _disparar_render()
        await asyncio.sleep(0.03)
        esperando = _job_do_render()
        liberar.set()
        await asyncio.wait_for(asyncio.gather(ocupante, tarefa), timeout=1)
        return esperando

    esperando = asyncio.run(_run())
    assert (esperando.estado, esperando.etapa) == (
        "aguardando",
        "Aguardando vez na fila de render",
    )
