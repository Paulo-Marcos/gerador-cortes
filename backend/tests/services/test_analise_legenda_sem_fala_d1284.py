"""D-1284: legenda sem fala no fim da análise vira aviso, não 500.

A análise cria os cortes e depois baixa a legenda de novo para dar a cada corte a
transcrição que a `trechos-expert` lê (D-976). Se essa legenda nova vinha sem fala
(RN-47), a `TranscricaoIndisponivelError` estourava com os cortes já importados e a
tela mostrava 500 "Erro na análise". E a sessão do banco ficava aberta durante o
download, contra a ADR-0016.
"""

import json
from contextlib import asynccontextmanager

import httpx
import pytest
import pytest_asyncio
from app.database import get_db
from app.domain.projeto.transcricao_utils import TranscricaoIndisponivelError
from app.models import Base, Corte, Projeto, StatusProjeto
from app.routers import claude_ia
from app.routers.errors import registrar_tratadores
from app.services import analise as analise_module
from app.services import depois_da_analise
from app.services.analise import AnaliseService
from app.services.claude_ia import ClaudeIaService
from app.services.corte import CorteService
from app.services.ingestao import IngestaoService
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

_FRASE = "então a gente precisa discutir isso com calma"
_SEM_FALA = TranscricaoIndisponivelError(
    "A legenda automática do YouTube veio sem fala: 35 caracteres por minuto."
)


def _falada(frase: str = _FRASE) -> list[dict]:
    return [{"start": s, "end": s + 4, "texto": frase} for s in range(0, 600, 4)]


_GRAVADA = json.dumps(_falada())


class _Sessoes:
    """A fábrica do banco, contando as sessões abertas agora."""

    def __init__(self, fabrica) -> None:
        self.fabrica = fabrica
        self.abertas = 0

    @asynccontextmanager
    async def __call__(self):
        self.abertas += 1
        try:
            async with self.fabrica() as db:
                yield db
        finally:
            self.abertas -= 1


@pytest_asyncio.fixture
async def sessoes(tmp_path, monkeypatch):
    engine = create_async_engine(f"sqlite+aiosqlite:///{(tmp_path / 'p.db').as_posix()}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    fabrica = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with fabrica() as db, db.begin():
        db.add(
            Projeto(
                id="p1",
                youtube_url="https://www.youtube.com/watch?v=pVpYFXQS5Gk",
                arquivo_video_path="video.mkv",
                duracao_segundos=600,
                transcricao_raw=_GRAVADA,
            )
        )
        db.add(Corte(id="c1", projeto_id="p1", numero=1))
    contador = _Sessoes(fabrica)
    monkeypatch.setattr(analise_module, "AsyncSessionLocal", contador)
    monkeypatch.setattr(depois_da_analise, "AsyncSessionLocal", contador)
    yield contador
    await engine.dispose()


@pytest.fixture
def diario(monkeypatch, sessoes) -> dict[str, list]:
    """O que cada colaborador recebeu: download (com as sessões abertas), sincronia, trechos."""
    registro: dict[str, list] = {"baixou_com_sessoes": [], "sincronizou": [], "trechos": []}

    async def gerar_cortes(_transcricao, _meta, provider="claude"):
        return {
            "cortes": [
                {"titulo_proposto": "A", "inicio_seg": 120},
                {"titulo_proposto": "B", "inicio_seg": 400},
            ]
        }

    async def importar(_projeto_id, cortes_data, *, descartados=None, origem="claude"):
        return [f"id-{c['titulo_proposto']}" for c in cortes_data]

    async def sincronizar(corte_id, db=None):
        registro["sincronizou"].append(corte_id)

    monkeypatch.setattr(ClaudeIaService, "gerar_cortes", staticmethod(gerar_cortes))
    monkeypatch.setattr(AnaliseService, "importar_resultado", staticmethod(importar))
    monkeypatch.setattr(CorteService, "sincronizar_transcricao_corte", staticmethod(sincronizar))
    monkeypatch.setattr(
        depois_da_analise,
        "disparar_trechos_dos_cortes_novos",
        lambda projeto_id, corte_ids, provider: registro["trechos"].append(corte_ids),
    )
    return registro


def _legenda_do_youtube(monkeypatch, diario, sessoes, resposta) -> None:
    async def extrair_legenda(projeto_id, url, video_path="", legenda_offset_ms=0, **_opcoes):
        diario["baixou_com_sessoes"].append(sessoes.abertas)
        if isinstance(resposta, Exception):
            raise resposta
        return resposta

    monkeypatch.setattr(IngestaoService, "_extrair_legenda", staticmethod(extrair_legenda))


async def _transcricao_gravada(sessoes) -> str:
    async with sessoes() as db:
        return (await db.get(Projeto, "p1")).transcricao_raw


@pytest_asyncio.fixture
async def cliente(sessoes):
    # A sessão da requisição não conta: a rota a solta antes do serviço (D-652).
    async def banco():
        async with sessoes.fabrica() as db:
            yield db

    app = FastAPI()
    registrar_tratadores(app)
    app.include_router(claude_ia.router, prefix="/api/claude")
    app.dependency_overrides[get_db] = banco
    transporte = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transporte, base_url="http://teste") as http:
        yield http


@pytest.mark.asyncio
async def test_rota_com_legenda_nova_sem_fala_devolve_os_cortes_e_o_motivo(
    cliente, sessoes, diario, monkeypatch
):
    _legenda_do_youtube(monkeypatch, diario, sessoes, _SEM_FALA)

    resposta = await cliente.post("/api/claude/projeto/p1/analisar")

    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert corpo["total_cortes"] == 2
    assert "veio sem fala" in corpo["aviso_transcricao"]
    assert diario["baixou_com_sessoes"] == [0]


@pytest.mark.asyncio
async def test_legenda_nova_sem_fala_nao_apaga_a_gravada_nem_dispara_trechos(
    sessoes, diario, monkeypatch
):
    _legenda_do_youtube(monkeypatch, diario, sessoes, _SEM_FALA)

    resultado = await AnaliseService.analisar_via_claude("p1")

    assert "veio sem fala" in resultado["aviso_transcricao"]
    assert await _transcricao_gravada(sessoes) == _GRAVADA
    assert diario["sincronizou"] == []
    assert diario["trechos"] == []


@pytest.mark.asyncio
async def test_controle_legenda_nova_boa_grava_sincroniza_e_dispara_sem_aviso(
    sessoes, diario, monkeypatch
):
    nova = _falada("agora com a legenda que o YouTube terminou de gerar")
    _legenda_do_youtube(monkeypatch, diario, sessoes, nova)

    resultado = await AnaliseService.analisar_via_claude("p1")

    assert "aviso_transcricao" not in resultado
    assert json.loads(await _transcricao_gravada(sessoes)) == nova
    assert diario["sincronizou"] == ["c1"]
    assert diario["trechos"] == [["id-A", "id-B"]]


@pytest.mark.asyncio
async def test_refazer_solta_a_sessao_antes_do_download(sessoes, diario, monkeypatch):
    """ADR-0016: nenhuma sessão aberta enquanto o yt-dlp baixa a legenda."""
    _legenda_do_youtube(monkeypatch, diario, sessoes, _falada())

    assert await depois_da_analise.refazer_transcricao_dos_cortes("p1") is True

    assert diario["baixou_com_sessoes"] == [0]


@pytest.mark.asyncio
async def test_reanalise_em_segundo_plano_mostra_o_motivo_no_status_da_live(
    sessoes, diario, monkeypatch
):
    """O "Reanalisar" não tem rota esperando a resposta: a tela lê o status da live.

    Antes da D-1284 o erro escapava e a live ia para `erro` com o motivo. O aviso
    não pode sumir no caminho: a live segue em `erro` com o motivo da RN-47.
    """
    _legenda_do_youtube(monkeypatch, diario, sessoes, _SEM_FALA)

    await AnaliseService.analisar_transcricao("p1")

    async with sessoes() as db:
        projeto = await db.get(Projeto, "p1")
    assert projeto.status == StatusProjeto.ERRO
    assert "veio sem fala" in projeto.erro_msg
    assert projeto.transcricao_raw == _GRAVADA


@pytest.mark.asyncio
async def test_controle_reanalise_sem_aviso_nao_marca_erro(sessoes, diario, monkeypatch):
    _legenda_do_youtube(monkeypatch, diario, sessoes, _falada())

    await AnaliseService.analisar_transcricao("p1")

    async with sessoes() as db:
        assert (await db.get(Projeto, "p1")).status != StatusProjeto.ERRO
