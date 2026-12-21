"""D-1318: a mesma live não é retomada duas vezes ao mesmo tempo.

A live continua em `erro` enquanto a legenda baixa (ou enquanto a transcrição no
computador roda), e o "Reiniciar" do card, outra aba ou o "Reiniciar falhados" a
retomavam de novo: segundo download, segunda análise.
"""

import asyncio
import sys

import pytest
import pytest_asyncio
from app import database
from app.core.channel_paths import resolver_do_projeto
from app.domain.compartilhado.erros import PedidoInvalido
from app.domain.projeto.transcricao_utils import TranscricaoIndisponivelError
from app.models import Base, Projeto, StatusProjeto
from app.services import progresso_do_projeto, reinicio_da_live
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

_COMECEI = "Comecei a transcrever o áudio no computador."


@pytest_asyncio.fixture
async def fabrica(tmp_path, monkeypatch):
    engine = create_async_engine(f"sqlite+aiosqlite:///{(tmp_path / 'p.db').as_posix()}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    f = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    original = database.AsyncSessionLocal
    for modulo in list(sys.modules.values()):
        if getattr(modulo, "AsyncSessionLocal", None) is original:
            monkeypatch.setattr(modulo, "AsyncSessionLocal", f)
    yield f
    await engine.dispose()


@pytest.fixture
def disparos(monkeypatch):
    nomes: list[str] = []

    def _registrar(coro, *, name=None):
        coro.close()
        nomes.append(name)

    monkeypatch.setattr(reinicio_da_live, "fire_and_forget", _registrar)
    return nomes


class LegendaLenta:
    """O download da legenda que só termina quando o teste manda.

    Só o primeiro pedido espera: um segundo, que não deveria existir, volta na hora
    e fica registrado em `pedidos`, em vez de pendurar o teste.
    """

    def __init__(self) -> None:
        self.pedidos: list[str] = []
        self.falha: Exception | None = None
        self._comecou = asyncio.Event()
        self._liberada = asyncio.Event()

    async def __call__(self, projeto, db):
        self.pedidos.append(projeto.id)
        if len(self.pedidos) == 1:
            self._comecou.set()
            await self._liberada.wait()
        if self.falha:
            raise self.falha
        return {"message": _COMECEI}

    async def comecar(self, pedido) -> asyncio.Task:
        """Dispara o pedido e volta quando ele está parado no download."""
        tarefa = asyncio.create_task(pedido)
        await asyncio.wait_for(self._comecou.wait(), 5)
        return tarefa

    def liberar(self) -> None:
        self._liberada.set()


@pytest.fixture
def legenda(monkeypatch):
    lenta = LegendaLenta()
    monkeypatch.setattr(reinicio_da_live, "refazer_transcricao_da_live", lenta)
    return lenta


async def _gravar(fabrica, projeto_id: str, *, video=True, **campos) -> None:
    if video:
        campos["arquivo_video_path"] = "video.mkv"
        arquivo = resolver_do_projeto("video.mkv", projeto_id)
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_bytes(b"mkv")
    campos.setdefault("status", StatusProjeto.ERRO)
    async with fabrica() as db:
        db.add(Projeto(id=projeto_id, youtube_url="https://youtu.be/live", **campos))
        await db.commit()


@pytest.mark.asyncio
async def test_o_card_nao_retoma_a_live_que_ja_esta_sendo_retomada(fabrica, legenda):
    await _gravar(fabrica, "a")
    primeiro = await legenda.comecar(reinicio_da_live.reiniciar_live("a"))

    with pytest.raises(PedidoInvalido, match="já está sendo reiniciada"):
        await reinicio_da_live.reiniciar_live("a")

    legenda.liberar()
    await primeiro
    assert legenda.pedidos == ["a"]


@pytest.mark.asyncio
async def test_o_global_deixa_a_live_que_o_card_esta_retomando(fabrica, legenda, disparos):
    await _gravar(fabrica, "a")
    do_card = await legenda.comecar(reinicio_da_live.reiniciar_live("a"))
    await _gravar(fabrica, "b", video=False)

    resposta = await reinicio_da_live.reiniciar_falhadas()

    assert resposta.ids == ["b"]
    assert resposta.message == (
        "Retomei 1 live (1 pelo download). Deixei 1 live que já estava em andamento."
    )
    legenda.liberar()
    await do_card
    assert legenda.pedidos == ["a"]


@pytest.mark.asyncio
async def test_a_live_na_fila_do_global_tambem_esta_tomada(fabrica, legenda, disparos):
    """O global espera uma legenda de cada vez: a que ainda não chegou a vez é dele."""
    await _gravar(fabrica, "a")
    await _gravar(fabrica, "b", video=False)
    do_global = await legenda.comecar(reinicio_da_live.reiniciar_falhadas())

    with pytest.raises(PedidoInvalido, match="já está sendo reiniciada"):
        await reinicio_da_live.reiniciar_live("b")

    legenda.liberar()
    resposta = await do_global
    assert resposta.total == 2
    assert disparos == ["reinicio-download-b"]


@pytest.mark.asyncio
async def test_dois_globais_ao_mesmo_tempo_retomam_cada_live_uma_vez(fabrica, legenda):
    await _gravar(fabrica, "a")
    await _gravar(fabrica, "b")
    primeiro = await legenda.comecar(reinicio_da_live.reiniciar_falhadas())

    segundo = await reinicio_da_live.reiniciar_falhadas()

    assert (segundo.total, segundo.ids) == (0, [])
    assert segundo.message == "Deixei 2 lives que já estavam em andamento."
    legenda.liberar()
    assert (await primeiro).total == 2
    assert sorted(legenda.pedidos) == ["a", "b"]


@pytest.mark.asyncio
async def test_a_live_transcrevendo_no_computador_nao_pede_a_legenda_de_novo(fabrica, legenda):
    """Sem legenda, a live segue em `erro` enquanto o computador transcreve (RN-49)."""
    await _gravar(fabrica, "a")
    legenda.liberar()
    canal = progresso_do_projeto.abrir("a")
    try:
        with pytest.raises(PedidoInvalido, match="já está sendo reiniciada"):
            await reinicio_da_live.reiniciar_live("a")
        resposta = await reinicio_da_live.reiniciar_falhadas()
    finally:
        progresso_do_projeto.fechar("a", canal)

    assert resposta.message == "Deixei 1 live que já estava em andamento."
    assert legenda.pedidos == []


@pytest.mark.asyncio
async def test_a_live_que_saiu_do_erro_durante_a_espera_nao_conta_como_falha(fabrica, monkeypatch):
    """Outro caminho ("Refazer transcrição" na tela da live) a tirou do erro."""
    await _gravar(fabrica, "a")
    await _gravar(fabrica, "b")

    async def _refazer(projeto, db):
        async with fabrica() as outra:
            for projeto_id in {"a", "b"} - {projeto.id}:
                (await outra.get(Projeto, projeto_id)).status = StatusProjeto.PRONTO
            await outra.commit()
        return {"message": _COMECEI}

    monkeypatch.setattr(reinicio_da_live, "refazer_transcricao_da_live", _refazer)

    resposta = await reinicio_da_live.reiniciar_falhadas()

    assert resposta.total == 1
    assert resposta.message == (
        "Retomei 1 live (1 pela transcrição). Deixei 1 live que já estava em andamento."
    )


@pytest.mark.asyncio
async def test_a_falha_libera_a_live_para_tentar_de_novo(fabrica, legenda):
    await _gravar(fabrica, "a")
    legenda.falha = TranscricaoIndisponivelError("O YouTube ainda não publicou a legenda.")
    legenda.liberar()

    for _ in range(2):
        with pytest.raises(PedidoInvalido, match="ainda não publicou"):
            await reinicio_da_live.reiniciar_live("a")

    assert legenda.pedidos == ["a", "a"]


@pytest.mark.asyncio
async def test_o_pedido_interrompido_libera_as_lives_que_tinha_tomado(fabrica, legenda):
    await _gravar(fabrica, "a")
    await _gravar(fabrica, "b")
    do_global = await legenda.comecar(reinicio_da_live.reiniciar_falhadas())

    do_global.cancel()
    with pytest.raises(asyncio.CancelledError):
        await do_global

    assert (await reinicio_da_live.reiniciar_falhadas()).total == 2
