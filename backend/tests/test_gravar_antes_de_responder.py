"""A resposta só sai depois de o banco gravar.

O `get_db` gravava DEPOIS de a resposta ir para a tela. Dois efeitos: o pedido
seguinte podia não achar o que acabou de ser salvo (criar um preset e escolhê-lo
como padrão), e uma gravação que falhava já tinha respondido sucesso.

O `TestClient` espera o pedido terminar inteiro e por isso não enxerga o defeito.
Aqui se olha o instante em que a resposta COMEÇA a sair, que é quando a tela age.

Pedido → teste:
- o pedido seguinte vê o que acabou de ser gravado, mesmo com o banco lento
  → `test_pedido_seguinte_ve_o_preset_criado`;
- gravação que falha não responde sucesso, e diz o que houve
  → `test_gravacao_que_falha_nao_responde_sucesso`;
- rota que recusa o pedido não grava nada → `test_rota_que_recusa_nao_grava`;
- rota nova não volta ao jeito antigo → `test_nenhuma_rota_grava_depois_de_responder`
  e `test_o_guardiao_enxerga_o_jeito_antigo`.
"""

import asyncio
import inspect
import json
import sys

import pytest
import pytest_asyncio
from app import database
from app.models import Base, LayoutPreset
from app.routers import presets as rota_presets
from app.routers.cortes_helpers import com_a_marca_das_cenas
from app.routers.errors import registrar_tratadores
from app.services import gancho_padrao_do_canal
from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

PRESET = {"nome": "Amarelo", "tipo": "gancho_short", "payload": {}}


@pytest_asyncio.fixture
async def fabrica(tmp_path, monkeypatch):
    """O `get_db` de verdade, num banco em arquivo: conexões separadas, como no app."""
    engine = create_async_engine(f"sqlite+aiosqlite:///{(tmp_path / 'projetos.db').as_posix()}")
    async with engine.begin() as conexao:
        await conexao.run_sync(Base.metadata.create_all)
    fabrica = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(database, "AsyncSessionLocal", fabrica)
    monkeypatch.setattr(gancho_padrao_do_canal, "AsyncSessionLocal", fabrica)
    monkeypatch.setattr(
        gancho_padrao_do_canal, "_banco_e_canal", lambda: (tmp_path / "settings.db", "meu")
    )
    yield fabrica
    await engine.dispose()


@pytest.fixture
def app(fabrica):
    app = FastAPI()
    registrar_tratadores(app)
    app.include_router(rota_presets.router, prefix="/api/presets")
    return app


async def _pedir(app, metodo, caminho, corpo, ao_comecar_a_responder=None):
    """Faz o pedido direto no ASGI; devolve (status, corpo) do que a tela recebeu."""
    escopo = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": metodo,
        "scheme": "http",
        "path": caminho,
        "raw_path": caminho.encode(),
        "root_path": "",
        "query_string": b"",
        "headers": [(b"host", b"localhost"), (b"content-type", b"application/json")],
        "client": ("127.0.0.1", 1),
        "server": ("127.0.0.1", 8000),
    }
    recebido = {"status": None, "corpo": b""}

    async def receber():
        return {"type": "http.request", "body": json.dumps(corpo).encode(), "more_body": False}

    async def enviar(mensagem):
        if mensagem["type"] == "http.response.start":
            recebido["status"] = mensagem["status"]
            return
        recebido["corpo"] += mensagem.get("body", b"")
        if ao_comecar_a_responder and not mensagem.get("more_body"):
            await ao_comecar_a_responder(json.loads(recebido["corpo"]))

    try:
        await app(escopo, receber, enviar)
    except OperationalError:
        # Como o uvicorn: a exceção vai para o log; a tela fica com o que recebeu.
        pass
    return recebido["status"], recebido["corpo"]


@pytest.mark.asyncio
async def test_pedido_seguinte_ve_o_preset_criado(app, monkeypatch):
    gravar = AsyncSession.commit

    async def gravar_devagar(self):
        await asyncio.sleep(0.05)
        await gravar(self)

    monkeypatch.setattr(AsyncSession, "commit", gravar_devagar)
    escolhas = []

    async def escolher_como_padrao(preset):
        escolhas.append(
            await _pedir(
                app, "PUT", "/api/presets/gancho/padrao-do-canal", {"preset_id": preset["id"]}
            )
        )

    status, _ = await _pedir(app, "POST", "/api/presets/layout", PRESET, escolher_como_padrao)

    assert status == 200
    assert [status for status, _ in escolhas] == [200], escolhas


@pytest.mark.asyncio
async def test_gravacao_que_falha_nao_responde_sucesso(app, fabrica, monkeypatch):
    async def banco_preso(self):
        raise OperationalError("COMMIT", {}, Exception("database is locked"))

    no_log = []
    # O logger direto, e não o caplog: outro teste da suíte muda a configuração de log.
    monkeypatch.setattr(database.logger, "exception", lambda _msg: no_log.append(sys.exc_info()[1]))
    with monkeypatch.context() as trocado:
        trocado.setattr(AsyncSession, "commit", banco_preso)
        status, corpo = await _pedir(app, "POST", "/api/presets/layout", PRESET)

    assert status == 500
    assert "Não foi possível salvar" in json.loads(corpo)["detail"]
    assert "database is locked" in str(no_log), "o motivo tem de ficar no log"
    assert await _quantos_presets(fabrica) == 0


@pytest.mark.asyncio
async def test_rota_que_recusa_nao_grava(app, fabrica):
    @app.post("/grava-e-recusa")
    async def grava_e_recusa(db: AsyncSession = Depends(database.get_db)):
        db.add(LayoutPreset(id="x", nome="x", tipo="gancho_short", payload="{}"))
        await db.flush()
        raise HTTPException(status_code=409, detail="não")

    status, _ = await _pedir(app, "POST", "/grava-e-recusa", {})

    assert status == 409
    assert await _quantos_presets(fabrica) == 0


async def _quantos_presets(fabrica) -> int:
    async with fabrica() as db:
        return await db.scalar(select(func.count()).select_from(LayoutPreset))


# --- o guardião ----------------------------------------------------------------

# Dependência com `yield` que pode terminar depois da resposta, porque não grava nada.
_PODEM_TERMINAR_DEPOIS = {com_a_marca_das_cenas}


def _terminam_depois(rotas) -> set[str]:
    """`rota: dependência` das que têm `yield` e só terminam depois de responder."""
    achadas = set()

    def descer(rota, dependencia):
        for sub in dependencia.dependencies:
            tem_yield = inspect.isasyncgenfunction(sub.call) or inspect.isgeneratorfunction(
                sub.call
            )
            if tem_yield and sub.scope != "function" and sub.call not in _PODEM_TERMINAR_DEPOIS:
                achadas.add(f"{rota.path}: {sub.call.__name__}")
            descer(rota, sub)

    for rota in rotas:
        if hasattr(rota, "dependant"):
            descer(rota, rota.dependant)
    return achadas


def _todas_as_rotas(app):
    rotas = []
    pendentes = list(app.routes)
    while pendentes:
        rota = pendentes.pop()
        rotas.append(rota)
        original = getattr(rota, "original_router", None)
        pendentes += list(getattr(original, "routes", None) or getattr(rota, "routes", None) or [])
    return rotas


def test_nenhuma_rota_grava_depois_de_responder():
    from app.main import app as do_app

    rotas = _todas_as_rotas(do_app)
    com_banco = [r for r in rotas if hasattr(r, "dependant") and _usa_o_banco(r.dependant)]

    assert len(com_banco) > 50, "o guardião deixou de enxergar as rotas"
    assert _terminam_depois(rotas) == set(), (
        'Dependência com `yield` precisa de Depends(..., scope="function"): sem ele, '
        "ela só termina, e grava, depois de a resposta sair."
    )


def _usa_o_banco(dependencia) -> bool:
    return any(
        sub.call is database.sessao_do_pedido or _usa_o_banco(sub)
        for sub in dependencia.dependencies
    )


def test_o_guardiao_enxerga_o_jeito_antigo():
    """Um guardião que nunca acha nada não guarda nada."""
    app = FastAPI()

    @app.get("/antiga")
    async def antiga(db: AsyncSession = Depends(database.sessao_do_pedido)): ...

    @app.get("/certa")
    async def certa(db: AsyncSession = Depends(database.get_db)): ...

    assert _terminam_depois(app.routes) == {"/antiga: sessao_do_pedido"}
