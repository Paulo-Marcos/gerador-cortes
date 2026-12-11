"""D-1283: pedir trechos com a legenda da live sem fala baixa a legenda de novo.

Em 09/12/2026 "Gerar trechos" devolveu zero três vezes (Opus e Gemini) no corte
6082f829: a IA recebeu nove minutos de "Língua estrangeira" e "Fore!". Agora,
antes de chamar a IA, a legenda da live é medida (RN-47); sem fala, ela é
baixada de novo. Se a nova tiver fala, os trechos seguem com ela; se não, a IA
não é chamada e o operador recebe o motivo.
"""

import json

import httpx
import pytest
import pytest_asyncio
from app.database import get_db
from app.domain.compartilhado.erros import PedidoInvalido
from app.domain.projeto.transcricao_utils import TranscricaoIndisponivelError
from app.models import Base, Corte, Projeto
from app.routers import claude_ia, cortes
from app.routers.errors import registrar_tratadores
from app.services import trechos_com_legenda
from app.services.corte import CorteService
from app.services.ingestao import IngestaoService
from app.services.projeto import ProjetoService
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

_FRASE = "então a gente precisa discutir isso com calma"
_RUIDO = ["Língua estrangeira.", "Fore!", "estrangeiro.", "[música]"]
_SEM_FALA = TranscricaoIndisponivelError("A legenda automática do YouTube veio sem fala.")


def _falada() -> list[dict]:
    return [{"start": s, "end": s + 4, "texto": _FRASE} for s in range(0, 600, 4)]


def _so_ruido() -> list[dict]:
    return [{"start": i * 21.0, "end": i * 21.0 + 2, "texto": _RUIDO[i % 4]} for i in range(215)]


@pytest_asyncio.fixture
async def fabrica(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{(tmp_path / 'p.db').as_posix()}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    await engine.dispose()


async def _live(fabrica, transcricao: list[dict]) -> None:
    async with fabrica() as db, db.begin():
        db.add(
            Projeto(
                id="p1",
                youtube_url="https://www.youtube.com/watch?v=pVpYFXQS5Gk",
                arquivo_video_path="video.mkv",
                transcricao_raw=json.dumps(transcricao),
            )
        )
        db.add(Corte(id="c1", projeto_id="p1", numero=1))


@pytest.fixture
def chamadas(monkeypatch):
    """Registra o que cada colaborador recebeu: legenda baixada, gravada, IA e lote."""
    registro: dict[str, list] = {"baixou": [], "gravou": [], "ia": [], "lote": []}

    async def gerar_trechos_via_claude(corte_id, provider="claude"):
        registro["ia"].append((corte_id, provider))
        return {"total_desvios": 1, "novos": 1}

    async def atualizar_transcricao(projeto_id, transcricao):
        registro["gravou"].append((projeto_id, transcricao))
        return 1

    def fire_and_forget(coro, name=""):
        registro["lote"].append(name)
        coro.close()

    monkeypatch.setattr(
        CorteService, "gerar_trechos_via_claude", staticmethod(gerar_trechos_via_claude)
    )
    monkeypatch.setattr(
        ProjetoService, "atualizar_transcricao", staticmethod(atualizar_transcricao)
    )
    monkeypatch.setattr(trechos_com_legenda, "fire_and_forget", fire_and_forget)
    return registro


def _legenda_do_youtube(monkeypatch, registro, resposta):
    async def extrair_legenda(projeto_id, url, video_path="", legenda_offset_ms=0, **_opcoes):
        registro["baixou"].append(projeto_id)
        if isinstance(resposta, Exception):
            raise resposta
        return resposta

    monkeypatch.setattr(IngestaoService, "_extrair_legenda", staticmethod(extrair_legenda))


async def _garantir(fabrica):
    async with fabrica() as db:
        await trechos_com_legenda.garantir_legenda_com_fala(db, "p1")


@pytest.mark.asyncio
async def test_com_fala_nao_baixa_nada(fabrica, chamadas, monkeypatch):
    await _live(fabrica, _falada())
    _legenda_do_youtube(monkeypatch, chamadas, _falada())

    await _garantir(fabrica)

    assert chamadas["baixou"] == []
    assert chamadas["gravou"] == []


@pytest.mark.asyncio
async def test_sem_fala_baixa_de_novo_e_grava_a_nova(fabrica, chamadas, monkeypatch):
    await _live(fabrica, _so_ruido())
    nova = _falada()
    _legenda_do_youtube(monkeypatch, chamadas, nova)

    await _garantir(fabrica)

    assert chamadas["baixou"] == ["p1"]
    assert chamadas["gravou"] == [("p1", nova)]


@pytest.mark.asyncio
async def test_sem_legenda_gravada_tambem_baixa(fabrica, chamadas, monkeypatch):
    await _live(fabrica, [])
    _legenda_do_youtube(monkeypatch, chamadas, _falada())

    await _garantir(fabrica)

    assert chamadas["baixou"] == ["p1"]


@pytest.mark.asyncio
async def test_se_a_nova_continua_sem_fala_recusa_sem_gravar(fabrica, chamadas, monkeypatch):
    await _live(fabrica, _so_ruido())
    _legenda_do_youtube(monkeypatch, chamadas, _SEM_FALA)

    with pytest.raises(PedidoInvalido, match="veio sem fala"):
        await _garantir(fabrica)

    assert chamadas["baixou"] == ["p1"]
    assert chamadas["gravou"] == []


# ─── pela rota, como a tela chama ────────────────────────────────────────────


@pytest_asyncio.fixture
async def cliente(fabrica):
    async def banco():
        async with fabrica() as db:
            yield db

    app = FastAPI()
    registrar_tratadores(app)
    app.include_router(claude_ia.router, prefix="/api/claude")
    app.include_router(cortes.router, prefix="/api/cortes")
    app.dependency_overrides[get_db] = banco
    transporte = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transporte, base_url="http://teste") as http:
        yield http


@pytest.mark.asyncio
async def test_rota_sem_fala_nao_chama_a_ia_e_devolve_o_motivo(
    fabrica, cliente, chamadas, monkeypatch
):
    await _live(fabrica, _so_ruido())
    _legenda_do_youtube(monkeypatch, chamadas, _SEM_FALA)

    resposta = await cliente.post("/api/claude/corte/c1/gerar-trechos?provider=gemini")

    assert resposta.status_code == 400
    assert "veio sem fala" in resposta.json()["detail"]
    assert chamadas["ia"] == []


@pytest.mark.asyncio
async def test_rota_com_a_nova_legenda_boa_segue_para_a_ia(fabrica, cliente, chamadas, monkeypatch):
    await _live(fabrica, _so_ruido())
    _legenda_do_youtube(monkeypatch, chamadas, _falada())

    resposta = await cliente.post("/api/claude/corte/c1/gerar-trechos?provider=gemini")

    assert resposta.status_code == 200, resposta.text
    assert chamadas["baixou"] == ["p1"]
    assert chamadas["ia"] == [("c1", "gemini")]


@pytest.mark.asyncio
async def test_lote_de_todos_sem_fala_nao_dispara(fabrica, cliente, chamadas, monkeypatch):
    await _live(fabrica, _so_ruido())
    _legenda_do_youtube(monkeypatch, chamadas, _SEM_FALA)

    resposta = await cliente.post("/api/cortes/projeto/p1/analisar-desvios-todos")

    assert resposta.status_code == 400
    assert "veio sem fala" in resposta.json()["detail"]
    assert chamadas["lote"] == []


@pytest.mark.asyncio
async def test_lote_de_todos_com_fala_dispara_em_segundo_plano(
    fabrica, cliente, chamadas, monkeypatch
):
    await _live(fabrica, _falada())
    _legenda_do_youtube(monkeypatch, chamadas, _falada())

    resposta = await cliente.post("/api/cortes/projeto/p1/analisar-desvios-todos")

    assert resposta.status_code == 200, resposta.text
    assert chamadas["baixou"] == []
    assert chamadas["lote"] == ["desvios-todos-p1"]
