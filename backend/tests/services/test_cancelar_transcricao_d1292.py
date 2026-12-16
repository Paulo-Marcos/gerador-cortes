"""D-1292: cancelar pela Fila encerra a transcrição no computador para quem a vê (RN-49).

A barra "Transcrevendo" ficava parada: o cancelamento não passa pela falha que avisa a
tela. Na ingestão, a live ficava em `transcrevendo`, de onde só um reinício a tirava.
"""

import asyncio

import pytest
from app.core.tarefas_ativas import TarefasAtivas
from app.models import Projeto, StatusProjeto
from app.services import (
    progresso_do_projeto,
    transcricao_em_segundo_plano,
    transcricao_interrompida,
)
from app.services.cancelamento_jobs import cancelar_job
from app.services.ingestao import IngestaoService
from app.services.tasks import fire_and_forget

from tests.services.test_transcricao_no_computador_d1286 import (  # noqa: F401 — fixtures
    _URL,
    _bloqueada,
    _mensagens,
    asr,
    fabrica,
    sincronizados,
)


@pytest.fixture
def no_meio(asr):  # noqa: F811
    """A transcrição de p1 parada no meio, até alguém cancelar."""
    asr["projeto"], asr["soltar"] = "p1", asyncio.Event()
    return asr


async def _ate_transcrever(asr) -> None:  # noqa: F811
    async def esperar():
        while asr["chamadas"] == 0:
            await asyncio.sleep(0.01)

    await asyncio.wait_for(esperar(), 5)


async def _cancelar_pela_fila(tarefa: asyncio.Task) -> None:
    cancelar_job(f"task:{tarefa.get_name()}")
    await asyncio.wait([tarefa], timeout=5)
    assert tarefa.cancelled()


@pytest.mark.asyncio
async def test_cancelar_encerra_a_barra_e_aparece_na_fila(
    fabrica,  # noqa: F811
    no_meio,
    sincronizados,  # noqa: F811
):
    transcricao_em_segundo_plano.iniciar("p1", "video.mkv", _bloqueada())
    tarefa = transcricao_em_segundo_plano._em_curso["p1"]
    await _ate_transcrever(no_meio)

    await _cancelar_pela_fila(tarefa)

    ultima = _mensagens(no_meio["fila"])[-1]
    assert ultima["status"] == "erro"
    assert "interrompida" in ultima["mensagem"]
    na_fila = {t.chave: t.estado for t in TarefasAtivas.listar()}
    assert na_fila[f"task:{tarefa.get_name()}"] == "cancelado"
    assert sincronizados == [], "nada pela metade vai para os cortes"


@pytest.mark.asyncio
async def test_depois_de_cancelar_da_para_transcrever_de_novo(
    fabrica,  # noqa: F811
    no_meio,
    sincronizados,  # noqa: F811
):
    transcricao_em_segundo_plano.iniciar("p1", "video.mkv", _bloqueada())
    await _ate_transcrever(no_meio)
    await _cancelar_pela_fila(transcricao_em_segundo_plano._em_curso["p1"])
    assert progresso_do_projeto.do_projeto("p1") is None
    no_meio["soltar"].set()

    assert transcricao_em_segundo_plano.iniciar("p1", "video.mkv", _bloqueada())
    await asyncio.wait_for(asyncio.shield(transcricao_em_segundo_plano._em_curso["p1"]), 5)

    assert no_meio["chamadas"] == 2
    assert sincronizados == ["p1"]


@pytest.mark.asyncio
async def test_cancelar_na_ingestao_tira_a_live_de_transcrevendo(
    fabrica,  # noqa: F811
    no_meio,
    monkeypatch,
    tmp_path,
):
    async def baixar(*_a, **_kw):
        return str(tmp_path / "p1" / "video.mkv")

    async def extrair(*_a, **_kw):
        raise _bloqueada()

    monkeypatch.setattr(IngestaoService, "_baixar_video", staticmethod(baixar))
    monkeypatch.setattr(IngestaoService, "_extrair_legenda", staticmethod(extrair))
    tarefa = fire_and_forget(IngestaoService.processar_projeto("p1", _URL), name="ingestao-p1")
    await _ate_transcrever(no_meio)
    async with fabrica() as db:
        assert (await db.get(Projeto, "p1")).status == StatusProjeto.TRANSCREVENDO

    await _cancelar_pela_fila(tarefa)

    async with fabrica() as db:
        projeto = await db.get(Projeto, "p1")
    assert projeto.status == StatusProjeto.ERRO
    assert "Refazer transcrição" in projeto.erro_msg
    assert projeto.arquivo_video_path == "video.mkv"
    assert _mensagens(no_meio["fila"])[-1]["status"] == "erro"


@pytest.mark.asyncio
async def test_cancelar_durante_a_legenda_tambem_solta_a_live(
    fabrica,  # noqa: F811
    monkeypatch,
    tmp_path,
):
    """O yt-dlp da legenda e do chat leva minutos, com a live já em `transcrevendo`."""
    na_legenda = asyncio.Event()

    async def baixar(*_a, **_kw):
        return str(tmp_path / "p1" / "video.mkv")

    async def extrair(*_a, **_kw):
        na_legenda.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(IngestaoService, "_baixar_video", staticmethod(baixar))
    monkeypatch.setattr(IngestaoService, "_extrair_legenda", staticmethod(extrair))
    async with fabrica() as db, db.begin():
        (await db.get(Projeto, "p1")).arquivo_video_path = ""
    tarefa = fire_and_forget(IngestaoService.processar_projeto("p1", _URL), name="ingestao-p1")
    await asyncio.wait_for(na_legenda.wait(), 5)

    await _cancelar_pela_fila(tarefa)

    async with fabrica() as db:
        projeto = await db.get(Projeto, "p1")
    assert projeto.status == StatusProjeto.ERRO
    # O vídeo ainda não foi registrado: o botão que serve é o da Biblioteca.
    assert "Reiniciar falhados" in projeto.erro_msg


@pytest.mark.asyncio
async def test_o_status_e_gravado_antes_de_a_tela_ser_avisada(
    fabrica,  # noqa: F811
    monkeypatch,
):
    """Ao receber o fim, a tela relê o projeto: avisada antes, leria `transcrevendo`."""
    async with fabrica() as db, db.begin():
        (await db.get(Projeto, "p1")).status = StatusProjeto.TRANSCREVENDO
    ordem: list[str] = []

    class _Canal:
        def put_nowait(self, update):
            ordem.append(update["status"])

    original = transcricao_interrompida.mudar_projeto

    def anotar(projeto, novo, *, origem):
        ordem.append("gravou")
        original(projeto, novo, origem=origem)

    monkeypatch.setattr(transcricao_interrompida, "mudar_projeto", anotar)
    with pytest.raises(asyncio.CancelledError):
        async with transcricao_interrompida.encerrando_se_cancelada("p1", _Canal()):
            raise asyncio.CancelledError

    assert ordem == ["gravou", "erro"]
