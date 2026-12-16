"""D-1295: as frestas que a D-1292 deixou no cancelamento da transcrição (RN-49).

N1 o status de live pronta/analisada não muda ao cancelar; N2 cancelar na gravação
final não prende a live; N3 um segundo cancelamento não corta o registro do primeiro;
N4 o yt-dlp da legenda e do chat morre, pelo PID, junto com o cancelamento.
"""

import asyncio

import pytest
from app.models import Projeto, StatusProjeto
from app.services import ingestao as modulo_ingestao
from app.services import legenda_do_youtube, transcricao_interrompida
from app.services.ingestao import IngestaoService
from app.services.legenda_do_youtube import baixar_legenda
from app.services.tasks import fire_and_forget

from tests.services.test_cancelar_transcricao_d1292 import (  # noqa: F401 — fixtures
    _cancelar_pela_fila,
)
from tests.services.test_transcricao_no_computador_d1286 import (  # noqa: F401 — fixtures
    _URL,
    fabrica,
)


class _Canal:
    def __init__(self) -> None:
        self.avisos: list[dict] = []

    def put_nowait(self, update: dict) -> None:
        self.avisos.append(update)


async def _cancelar_dentro_do_bloco(projeto_id: str, canal: _Canal) -> None:
    with pytest.raises(asyncio.CancelledError):
        async with transcricao_interrompida.encerrando_se_cancelada(projeto_id, canal):
            raise asyncio.CancelledError


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [StatusProjeto.PRONTO, StatusProjeto.ANALISADO])
async def test_cancelar_a_transcricao_refeita_nao_muda_o_status_da_live(
    fabrica,  # noqa: F811
    status,
):
    """Refazer a transcrição de uma live pronta: cancelar não a rebaixa para erro."""
    async with fabrica() as db, db.begin():
        projeto = await db.get(Projeto, "p1")
        projeto.status = status
        projeto.erro_msg = ""

    canal = _Canal()
    await _cancelar_dentro_do_bloco("p1", canal)

    async with fabrica() as db:
        projeto = await db.get(Projeto, "p1")
    assert projeto.status == status
    assert projeto.erro_msg == ""
    assert canal.avisos[-1]["status"] == "erro", "a barra encerra mesmo assim"


@pytest.mark.asyncio
async def test_cancelar_na_gravacao_final_da_ingestao_tira_a_live_de_transcrevendo(
    fabrica,  # noqa: F811
    monkeypatch,
    tmp_path,
):
    na_gravacao = asyncio.Event()
    gravacoes: list[list] = []

    async def baixar(*_a, **_kw):
        return str(tmp_path / "p1" / "video.mkv")

    async def extrair(*_a, **_kw):
        return [{"start": 0.0, "end": 1.0, "texto": "oi"}]

    async def salvar(_projeto_id, transcricao, _video_path):
        gravacoes.append(transcricao)
        na_gravacao.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(IngestaoService, "_baixar_video", staticmethod(baixar))
    monkeypatch.setattr(IngestaoService, "_extrair_legenda", staticmethod(extrair))
    monkeypatch.setattr(IngestaoService, "_salvar_transcricao", staticmethod(salvar))
    tarefa = fire_and_forget(IngestaoService.processar_projeto("p1", _URL), name="ingestao-p1")
    await asyncio.wait_for(na_gravacao.wait(), 5)

    await _cancelar_pela_fila(tarefa)

    async with fabrica() as db:
        projeto = await db.get(Projeto, "p1")
    assert projeto.status == StatusProjeto.ERRO
    assert gravacoes, "o cancelamento pegou a gravação final, não outra"


@pytest.mark.asyncio
async def test_um_segundo_cancelamento_nao_corta_o_registro_do_primeiro(monkeypatch):
    registrando, liberar = asyncio.Event(), asyncio.Event()
    registrou: list[bool] = []

    async def registrar(_projeto_id):
        registrando.set()
        await liberar.wait()
        registrou.append(True)
        return "interrompida"

    monkeypatch.setattr(transcricao_interrompida, "_registrar_cancelamento", registrar)
    canal = _Canal()

    async def rodar():
        async with transcricao_interrompida.encerrando_se_cancelada("p1", canal):
            await asyncio.Event().wait()

    tarefa = asyncio.ensure_future(rodar())
    await asyncio.sleep(0)
    tarefa.cancel()
    await asyncio.wait_for(registrando.wait(), 5)
    tarefa.cancel()  # o segundo, colado no primeiro
    await asyncio.sleep(0)
    liberar.set()
    await asyncio.wait([tarefa], timeout=5)

    assert registrou == [True]
    assert canal.avisos == [{"status": "erro", "mensagem": "interrompida"}]
    assert tarefa.cancelled()


class _ProcessoQueNaoAcaba:
    pid = 4242

    async def communicate(self):
        await asyncio.Event().wait()


@pytest.fixture
def yt_dlp_vivo(monkeypatch):
    """Um yt-dlp que nunca termina, e o registro de quem foi encerrado e como."""
    encerrados: list[int] = []
    comecou = asyncio.Event()

    async def abrir(*_cmd, **_kw):
        comecou.set()
        return _ProcessoQueNaoAcaba()

    monkeypatch.setattr(asyncio, "create_subprocess_exec", abrir)
    monkeypatch.setattr(legenda_do_youtube, "encerrar_arvore", encerrados.append)
    monkeypatch.setattr(modulo_ingestao, "encerrar_arvore", encerrados.append)
    return encerrados, comecou


@pytest.mark.asyncio
async def test_cancelar_a_legenda_encerra_o_yt_dlp_pelo_pid(yt_dlp_vivo, tmp_path):
    encerrados, comecou = yt_dlp_vivo
    tarefa = asyncio.ensure_future(baixar_legenda(_URL, tmp_path))
    await asyncio.wait_for(comecou.wait(), 5)

    tarefa.cancel()
    await asyncio.wait([tarefa], timeout=5)

    assert tarefa.cancelled()
    assert encerrados == [_ProcessoQueNaoAcaba.pid]


@pytest.mark.asyncio
async def test_cancelar_o_chat_encerra_o_yt_dlp_pelo_pid(yt_dlp_vivo, tmp_path):
    encerrados, comecou = yt_dlp_vivo
    tarefa = asyncio.ensure_future(IngestaoService._baixar_chat_replay(_URL, tmp_path))
    await asyncio.wait_for(comecou.wait(), 5)

    tarefa.cancel()
    await asyncio.wait([tarefa], timeout=5)

    assert tarefa.cancelled()
    assert encerrados == [_ProcessoQueNaoAcaba.pid]
