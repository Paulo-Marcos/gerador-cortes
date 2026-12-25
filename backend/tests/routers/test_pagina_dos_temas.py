"""RN-63: a página dos temas lê tudo o que o canal guardou e corrige a anotação."""

from __future__ import annotations

from datetime import datetime

import pytest
import pytest_asyncio
from app.migrations import migrar_schema
from app.models import PassagemGuardada, Tema
from app.routers import temas as rota
from app.routers.errors import registrar_tratadores
from app.services import passagens
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


def _passagem(passagem_id: str, tema_id: str, dia: int, **campos) -> PassagemGuardada:
    return PassagemGuardada(
        id=passagem_id,
        tema_id=tema_id,
        video_id=f"video-{dia:05d}",
        url_da_live=f"https://www.youtube.com/watch?v=video-{dia:05d}",
        inicio_seg=10.0,
        fim_seg=20.5,
        criado_em=datetime(2026, 12, dia),
        **campos,
    )


@pytest_asyncio.fixture
async def api(monkeypatch, tmp_path):
    """Só temas e passagens, sem projeto nem corte: é o banco depois de excluir as lives."""
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'canal.db'}")
    async with engine.begin() as conn:
        await migrar_schema(conn)
    fabrica = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(passagens, "AsyncSessionLocal", fabrica)
    async with fabrica() as db, db.begin():
        db.add_all([Tema(id="t1", nome="Platão", chave="platao")])
        db.add_all([Tema(id="t2", nome="Ética", chave="etica")])
        await db.flush()
        db.add(_passagem("a", "t1", 1, data_da_live="20261020", fala="a caverna"))
        db.add(_passagem("b", "t2", 3, anotacao="abre o vídeo"))
        db.add(_passagem("c", "t1", 2))
    app = FastAPI()
    registrar_tratadores(app)
    app.include_router(rota.router, prefix="/api/temas")
    async with AsyncClient(transport=ASGITransport(app), base_url="http://teste") as cliente:
        yield cliente
    await engine.dispose()


async def _guardadas(api) -> list[dict]:
    resposta = await api.get("/api/temas/passagens")
    assert resposta.status_code == 200
    return resposta.json()["passagens"]


@pytest.mark.asyncio
async def test_lista_todos_os_temas_com_a_guardada_por_ultimo_primeiro(api):
    assert [(p["id"], p["tema"]) for p in await _guardadas(api)] == [
        ("b", "Ética"),
        ("c", "Platão"),
        ("a", "Platão"),
    ]


@pytest.mark.asyncio
async def test_a_passagem_diz_de_que_live_veio_mesmo_sem_a_live_no_app(api):
    assert (await _guardadas(api))[-1] == {
        "id": "a",
        "tema": "Platão",
        "tema_id": "t1",
        "inicio_seg": 10.0,
        "fim_seg": 20.5,
        "fala": "a caverna",
        "anotacao": "",
        "url_da_live": "https://www.youtube.com/watch?v=video-00001",
        "data_da_live": "20261020",
    }


@pytest.mark.asyncio
async def test_anotar_troca_so_a_anotacao_daquela_passagem(api):
    antes = {p["id"]: p for p in await _guardadas(api)}

    resposta = await api.put("/api/temas/passagens/b/anotacao", json={"anotacao": "  fecha  "})

    assert resposta.status_code == 204
    depois = {p["id"]: p for p in await _guardadas(api)}
    assert depois == antes | {"b": antes["b"] | {"anotacao": "fecha"}}


@pytest.mark.asyncio
async def test_anotacao_vazia_apaga_a_que_havia(api):
    assert (
        await api.put("/api/temas/passagens/b/anotacao", json={"anotacao": " "})
    ).status_code == 204
    assert (await _guardadas(api))[0]["anotacao"] == ""


@pytest.mark.asyncio
async def test_anotar_a_que_ja_saiu_diz_o_que_houve(api):
    resposta = await api.put("/api/temas/passagens/nao-ha/anotacao", json={"anotacao": "x"})
    assert resposta.status_code == 404
    assert resposta.json()["detail"] == "Esta passagem já não está guardada."
