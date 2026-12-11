"""D-1284: pedir trechos baixa só a legenda, e uma vez só por live.

A D-1283 passou a baixar a legenda da live de novo antes dos trechos quando a
gravada não tem fala (RN-47). O download era o mesmo da ingestão, que traz junto o
chat replay: o clique em "Gerar trechos" podia esperar até 30 min por um arquivo que
os trechos não leem. E dois cliques em cortes da mesma live baixavam ao mesmo
tempo na mesma pasta `subtitles/`.
"""

import asyncio
import json

import pytest
import pytest_asyncio
from app.domain.compartilhado.erros import PedidoInvalido
from app.domain.projeto.transcricao_utils import TranscricaoIndisponivelError
from app.models import Base, Projeto
from app.services import ingestao as ingestao_module
from app.services import trechos_com_legenda
from app.services.ingestao import IngestaoService
from app.services.projeto import ProjetoService
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

_URL = "https://www.youtube.com/watch?v=pVpYFXQS5Gk"
_FRASE = "então a gente precisa discutir isso com calma"
_RUIDO = ["Língua estrangeira.", "Fore!", "estrangeiro.", "[música]"]


def _so_ruido() -> list[dict]:
    return [{"start": i * 21.0, "end": i * 21.0 + 2, "texto": _RUIDO[i % 4]} for i in range(215)]


def _falada() -> list[dict]:
    return [{"start": s, "end": s + 4, "texto": _FRASE} for s in range(0, 600, 4)]


def _json3_falado() -> str:
    eventos = [
        {"tStartMs": s * 1000, "dDurationMs": 4000, "segs": [{"utf8": _FRASE}]}
        for s in range(0, 600, 4)
    ]
    return json.dumps({"events": eventos})


@pytest_asyncio.fixture
async def fabrica(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{(tmp_path / 'p.db').as_posix()}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    fabrica = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with fabrica() as db, db.begin():
        db.add(
            Projeto(
                id="p1",
                youtube_url=_URL,
                arquivo_video_path="video.mkv",
                transcricao_raw=json.dumps(_so_ruido()),
            )
        )
    yield fabrica
    await engine.dispose()


@pytest.fixture
def gravadas(monkeypatch) -> list:
    registro: list = []

    async def atualizar_transcricao(projeto_id, transcricao):
        registro.append(projeto_id)
        return 0

    monkeypatch.setattr(
        ProjetoService, "atualizar_transcricao", staticmethod(atualizar_transcricao)
    )
    return registro


async def _garantir(fabrica) -> None:
    async with fabrica() as db:
        await trechos_com_legenda.garantir_legenda_com_fala(db, "p1")


# ─── só a legenda, sem o chat ────────────────────────────────────────────────


class _ProcessoFake:
    returncode = 0
    pid = 0

    async def communicate(self):
        return b"", b""


@pytest.fixture
def yt_dlp(monkeypatch, tmp_path) -> list[list[str]]:
    """O yt-dlp de mentira: guarda cada linha de comando; a legenda já está na pasta."""
    subs = tmp_path / "p1" / "subtitles"
    subs.mkdir(parents=True)
    (subs / "sub.pt.json3").write_text(_json3_falado(), encoding="utf-8")
    comandos: list[list[str]] = []

    async def rodar(*argv, **_kwargs):
        comandos.append([str(a) for a in argv])
        return _ProcessoFake()

    monkeypatch.setattr(ingestao_module, "projetos_dir", lambda: tmp_path)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", rodar)
    return comandos


def _baixou_o_chat(comandos: list[list[str]]) -> bool:
    return any("live_chat" in comando for comando in comandos)


@pytest.mark.asyncio
async def test_trechos_baixam_a_legenda_sem_o_chat(fabrica, gravadas, yt_dlp):
    await _garantir(fabrica)

    assert yt_dlp, "a legenda sem fala tinha de ser baixada de novo"
    assert not _baixou_o_chat(yt_dlp)
    assert gravadas == ["p1"]


@pytest.mark.asyncio
async def test_controle_a_ingestao_continua_baixando_o_chat(yt_dlp):
    """O chat é a pista de audiência da análise: quem ingere a live segue baixando."""
    await IngestaoService._extrair_legenda("p1", _URL)

    assert _baixou_o_chat(yt_dlp)


# ─── um download por live ────────────────────────────────────────────────────


@pytest.fixture
def download_preso(monkeypatch):
    """`_extrair_legenda` que só termina quando o teste solta; conta as chamadas.

    Também conta quem já espera um download (`asyncio.shield`): o teste solta só
    quando os dois pedidos chegaram, sem depender de quanto tempo cada um leva
    para ler o banco.
    """
    estado = {"chamadas": 0, "resposta": _falada(), "esperando": 0}
    comecou, soltar, os_dois_esperam = asyncio.Event(), asyncio.Event(), asyncio.Event()
    blindar = asyncio.shield

    def shield(tarefa):
        estado["esperando"] += 1
        if estado["esperando"] == 2:
            os_dois_esperam.set()
        return blindar(tarefa)

    async def extrair_legenda(projeto_id, url, video_path="", legenda_offset_ms=0, **_opcoes):
        estado["chamadas"] += 1
        comecou.set()
        await soltar.wait()
        if isinstance(estado["resposta"], Exception):
            raise estado["resposta"]
        return estado["resposta"]

    monkeypatch.setattr(IngestaoService, "_extrair_legenda", staticmethod(extrair_legenda))
    monkeypatch.setattr(asyncio, "shield", shield)
    estado["comecou"], estado["soltar"] = comecou, soltar
    estado["os_dois_esperam"] = os_dois_esperam
    return estado


async def _dois_pedidos_juntos(fabrica, download_preso) -> list:
    pedidos = [asyncio.create_task(_garantir(fabrica)) for _ in range(2)]
    await asyncio.wait_for(download_preso["comecou"].wait(), 5)
    # O segundo pedido chega com o primeiro ainda baixando.
    await asyncio.wait_for(download_preso["os_dois_esperam"].wait(), 5)
    download_preso["soltar"].set()
    return await asyncio.wait_for(asyncio.gather(*pedidos, return_exceptions=True), 5)


@pytest.mark.asyncio
async def test_dois_pedidos_da_mesma_live_baixam_uma_vez(fabrica, gravadas, download_preso):
    resultados = await _dois_pedidos_juntos(fabrica, download_preso)

    assert resultados == [None, None]
    assert download_preso["chamadas"] == 1
    assert gravadas == ["p1"]


@pytest.mark.asyncio
async def test_os_dois_recebem_o_motivo_quando_a_nova_tambem_vem_sem_fala(
    fabrica, gravadas, download_preso
):
    download_preso["resposta"] = TranscricaoIndisponivelError("A legenda veio sem fala.")

    resultados = await _dois_pedidos_juntos(fabrica, download_preso)

    assert download_preso["chamadas"] == 1
    assert all(isinstance(r, PedidoInvalido) for r in resultados)
    assert all("veio sem fala" in str(r) for r in resultados)
    assert gravadas == []


@pytest.mark.asyncio
async def test_pedido_depois_do_download_terminar_baixa_de_novo(fabrica, gravadas, download_preso):
    """O download único vale enquanto está em voo: não vira cache da legenda."""
    download_preso["soltar"].set()
    download_preso["resposta"] = TranscricaoIndisponivelError("A legenda veio sem fala.")

    for _ in range(2):
        with pytest.raises(PedidoInvalido):
            await _garantir(fabrica)

    assert download_preso["chamadas"] == 2
