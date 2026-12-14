"""D-1286, RN-49: a legenda do YouTube que falta, vem sem fala ou é bloqueada cai
na transcrição feita no computador (faster-whisper), em segundo plano.

Em 06/12/2026 a live pVpYFXQS5Gk ficou sem trechos: a legenda baixada de novo era
ruído (35 caracteres por minuto) e as faixas traduzidas tomavam HTTP 429. O vídeo
estava no disco o tempo todo.
"""

import asyncio
import json
import sys

import httpx
import pytest
import pytest_asyncio
from app import database
from app.core import channel_paths
from app.domain.compartilhado.erros import PedidoInvalido
from app.domain.projeto.legenda_ausente import LegendaBloqueadaError
from app.domain.projeto.legenda_com_fala import exigir_fala
from app.domain.projeto.transcricao_utils import TranscricaoIndisponivelError
from app.infrastructure import asr_local
from app.models import Base, Corte, Projeto, StatusProjeto
from app.routers import projetos as rota_projetos
from app.routers.errors import registrar_tratadores
from app.services import progresso_do_projeto, transcricao_em_segundo_plano, trechos_com_legenda
from app.services.corte import CorteService
from app.services.ingestao import IngestaoService
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

_URL = "https://youtu.be/pVpYFXQS5Gk"
_FRASE = "a gente votou favorável e vou explicar por que"
_RUIDO = ["Língua estrangeira.", "Fore!", "estrangeiro.", "[música]"]


def _falas_do_audio() -> list[dict]:
    return [
        {
            "start": float(s),
            "end": s + 4.0,
            "texto": _FRASE,
            "palavras": [{"texto": "a", "inicio_seg": float(s), "fim_seg": s + 0.2}],
        }
        for s in range(0, 600, 4)
    ]


def _sem_fala() -> TranscricaoIndisponivelError:
    ruido = [{"start": i * 21.0, "end": i * 21.0 + 2, "texto": _RUIDO[i % 4]} for i in range(215)]
    try:
        exigir_fala(ruido)
    except TranscricaoIndisponivelError as exc:
        return exc
    raise AssertionError("o ruído tinha de ser recusado pela RN-47")


def _bloqueada() -> LegendaBloqueadaError:
    return LegendaBloqueadaError("O YouTube bloqueou o download da legenda (HTTP 429).")


@pytest.fixture
def asr(monkeypatch):
    """O faster-whisper de mentira: instalado, conta as chamadas e pode ser segurado."""
    estado = {"chamadas": 0, "soltar": None, "canal": None}

    async def transcrever_falas(video_path, ao_avancar):
        estado["chamadas"] += 1
        canal = progresso_do_projeto.do_projeto(estado.get("projeto", "proj-1"))
        estado["fila"] = canal.inscrever() if canal else None
        ao_avancar(50.0)
        if estado["soltar"] is not None:
            await estado["soltar"].wait()
        return _falas_do_audio()

    monkeypatch.setattr(asr_local, "instalado", lambda: True)
    monkeypatch.setattr(asr_local, "transcrever_falas", transcrever_falas)
    return estado


def _mensagens(fila: asyncio.Queue) -> list[dict]:
    mensagens = []
    while not fila.empty():
        mensagens.append(fila.get_nowait())
    return mensagens


# ─── ingestão ────────────────────────────────────────────────────────────────


@pytest.fixture
def ingestao(monkeypatch, tmp_path):
    video = tmp_path / "video.mkv"
    video.write_bytes(b"mkv")
    registro = {"salvos": [], "status": [], "legenda": _sem_fala()}

    async def baixar(*_a, **_kw):
        return str(video)

    async def extrair(*_a, **_kw):
        raise registro["legenda"]

    async def salvar(projeto_id, transcricao, video_path):
        registro["salvos"].append(transcricao)

    async def mudar_status(projeto_id, status, erro=""):
        registro["status"].append((status, erro))

    monkeypatch.setattr(IngestaoService, "_baixar_video", baixar)
    monkeypatch.setattr(IngestaoService, "_extrair_legenda", extrair)
    monkeypatch.setattr(IngestaoService, "_salvar_transcricao", salvar)
    monkeypatch.setattr(IngestaoService, "_atualizar_status", mudar_status)
    return registro


@pytest.mark.asyncio
@pytest.mark.parametrize("legenda", [_sem_fala(), _bloqueada()], ids=["sem-fala", "429"])
async def test_a_ingestao_transcreve_no_computador(ingestao, asr, legenda):
    ingestao["legenda"] = legenda

    await IngestaoService.processar_projeto("proj-1", _URL)

    assert asr["chamadas"] == 1
    gravada = ingestao["salvos"][-1]
    assert gravada[0]["texto"] == _FRASE
    assert gravada[0]["palavras"] == [{"texto": "a", "inicio_seg": 0.0, "fim_seg": 0.2}]
    assert ingestao["status"][-1] == (StatusProjeto.PRONTO, "")


@pytest.mark.asyncio
async def test_a_barra_diz_por_que_esta_transcrevendo_e_avisa_do_modelo(ingestao, asr):
    ingestao["legenda"] = _bloqueada()

    await IngestaoService.processar_projeto("proj-1", _URL)
    # O avanço vem da thread do modelo por `call_soon_threadsafe`; os dublês daqui
    # nunca suspendem, então uma volta no loop entrega o que ficou agendado.
    await asyncio.sleep(0)

    mensagens = _mensagens(asr["fila"])
    transcrevendo = [m for m in mensagens if m["status"] == "transcrevendo"]
    assert transcrevendo[-1]["progresso"] == 50.0
    assert "429" in transcrevendo[-1]["mensagem"]
    assert "modelo" in transcrevendo[-1]["mensagem"]


@pytest.mark.asyncio
async def test_sem_o_faster_whisper_a_ingestao_para_com_o_motivo(ingestao, monkeypatch):
    monkeypatch.setattr(asr_local, "instalado", lambda: False)
    ingestao["legenda"] = _bloqueada()

    await IngestaoService.processar_projeto("proj-1", _URL)

    status, erro = ingestao["status"][-1]
    assert status == StatusProjeto.ERRO
    assert "bloqueou" in erro
    assert "bootstrap" in erro


@pytest.mark.asyncio
async def test_o_audio_sem_fala_tambem_e_recusado(ingestao, asr, monkeypatch):
    async def so_ruido(video_path, ao_avancar):
        return [{"start": 0.0, "end": 600.0, "texto": "[música]", "palavras": []}]

    monkeypatch.setattr(asr_local, "transcrever_falas", so_ruido)

    await IngestaoService.processar_projeto("proj-1", _URL)

    status, erro = ingestao["status"][-1]
    assert status == StatusProjeto.ERRO
    assert "sem fala" in erro
    assert "computador" in erro


# ─── live já baixada: segundo plano ──────────────────────────────────────────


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
    monkeypatch.setattr(channel_paths, "projetos_dir", lambda: tmp_path)
    (tmp_path / "p1").mkdir()
    (tmp_path / "p1" / "video.mkv").write_bytes(b"mkv")
    ruido = [{"start": i * 21.0, "end": i * 21.0 + 2, "texto": _RUIDO[i % 4]} for i in range(215)]
    async with f() as db:
        db.add(
            Projeto(
                id="p1",
                youtube_url=_URL,
                arquivo_video_path="video.mkv",
                status=StatusProjeto.ERRO,
                erro_msg="O YouTube ainda não publicou as legendas.",
                transcricao_raw=json.dumps(ruido),
            )
        )
        db.add(
            Corte(
                id="c1",
                projeto_id="p1",
                numero=1,
                titulo_proposto="Corte",
                inicio_hms="00:00:10",
                fim_hms="00:01:00",
                inicio_seg=10.0,
                fim_seg=60.0,
            )
        )
        await db.commit()
    yield f
    await engine.dispose()


@pytest.fixture
def legenda_bloqueada(monkeypatch):
    async def extrair(*_a, **_kw):
        raise _bloqueada()

    monkeypatch.setattr(IngestaoService, "_extrair_legenda", staticmethod(extrair))


@pytest.fixture
def sincronizados(monkeypatch) -> list:
    registro: list = []

    async def sincronizar(projeto_id, db):
        registro.append(projeto_id)
        return 1

    monkeypatch.setattr(
        CorteService, "sincronizar_transcricao_do_projeto", staticmethod(sincronizar)
    )
    return registro


@pytest_asyncio.fixture
async def cliente(fabrica):
    app = FastAPI()
    app.include_router(rota_projetos.router, prefix="/api/projetos")
    registrar_tratadores(app)
    transporte = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transporte, base_url="http://teste") as c:
        yield c


async def _esperar_o_segundo_plano(projeto_id: str) -> None:
    tarefa = transcricao_em_segundo_plano._em_curso.get(projeto_id)
    assert tarefa is not None, "a transcrição no computador tinha de estar rodando"
    await asyncio.wait_for(asyncio.shield(tarefa), 5)


@pytest.mark.asyncio
async def test_refazer_responde_antes_de_transcrever_e_grava_depois(
    cliente, fabrica, asr, legenda_bloqueada, sincronizados
):
    asr["projeto"], asr["soltar"] = "p1", asyncio.Event()

    resposta = await asyncio.wait_for(cliente.post("/api/projetos/p1/refazer-transcricao"), 5)

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["transcrevendo_no_computador"] is True
    assert "429" in corpo["message"]
    async with fabrica() as db:
        assert "Fore!" in (await db.get(Projeto, "p1")).transcricao_raw

    asr["soltar"].set()
    await _esperar_o_segundo_plano("p1")

    async with fabrica() as db:
        projeto = await db.get(Projeto, "p1")
    assert json.loads(projeto.transcricao_raw)[0]["texto"] == _FRASE
    # RN-02: o erro por falta de legenda acaba quando a transcrição chega.
    assert projeto.status == StatusProjeto.PRONTO
    assert projeto.erro_msg == ""
    assert sincronizados == ["p1"]


@pytest.mark.asyncio
async def test_a_tela_recebe_o_progresso_e_o_fim(
    cliente, fabrica, asr, legenda_bloqueada, sincronizados
):
    asr["projeto"] = "p1"

    await cliente.post("/api/projetos/p1/refazer-transcricao")
    await _esperar_o_segundo_plano("p1")

    estados = [m["status"] for m in _mensagens(asr["fila"])]
    assert "transcrevendo" in estados
    assert estados[-1] == "pronto"


@pytest.mark.asyncio
async def test_controle_sem_o_faster_whisper_o_refazer_segue_respondendo_400(
    cliente, monkeypatch, legenda_bloqueada
):
    monkeypatch.setattr(asr_local, "instalado", lambda: False)

    resposta = await cliente.post("/api/projetos/p1/refazer-transcricao")

    assert resposta.status_code == 400
    assert "bloqueou" in resposta.json()["detail"]


@pytest.mark.asyncio
async def test_dois_pedidos_transcrevem_uma_vez(fabrica, asr, sincronizados):
    asr["projeto"], asr["soltar"] = "p1", asyncio.Event()
    video = str(channel_paths.projetos_dir() / "p1" / "video.mkv")

    assert transcricao_em_segundo_plano.iniciar("p1", video, _bloqueada())
    assert transcricao_em_segundo_plano.iniciar("p1", video, _bloqueada())
    await asyncio.sleep(0)
    asr["soltar"].set()
    await _esperar_o_segundo_plano("p1")

    assert asr["chamadas"] == 1


@pytest.mark.asyncio
async def test_os_trechos_explicam_e_comecam_a_transcrever(
    fabrica, asr, sincronizados, monkeypatch
):
    asr["projeto"] = "p1"

    async def extrair(*_a, **_kw):
        raise _sem_fala()

    monkeypatch.setattr(IngestaoService, "_extrair_legenda", staticmethod(extrair))

    with pytest.raises(PedidoInvalido, match="computador"):
        async with fabrica() as db:
            await trechos_com_legenda.garantir_legenda_com_fala(db, "p1")

    await _esperar_o_segundo_plano("p1")
    assert asr["chamadas"] == 1
