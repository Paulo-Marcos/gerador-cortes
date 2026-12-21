"""D-1314: a rota `reiniciar-download` saiu.

Ela gravava `None` em `transcricao_raw`, coluna NOT NULL: todo pedido estourava
`IntegrityError` no commit. Ninguém a chamava, e quem reinicia a live em erro é
o `POST /api/projetos/{id}/reiniciar` (D-1308), que preserva o que já foi feito.
"""

import pytest
import pytest_asyncio
from app.database import get_db
from app.models import Projeto, StatusProjeto
from app.models.base import Base
from app.routers import projetos as projetos_router
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine


@pytest_asyncio.fixture
async def sessoes(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'd1314.db'}")
    async with engine.begin() as conexao:
        await conexao.run_sync(Base.metadata.create_all)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@pytest.mark.asyncio
async def test_chamar_a_rota_antiga_responde_404_e_nao_apaga_nada(sessoes, monkeypatch):
    disparos = []
    monkeypatch.setattr(
        projetos_router, "fire_and_forget", lambda coro, name=None: disparos.append(name)
    )
    async with sessoes() as db:
        db.add(
            Projeto(
                id="p1",
                youtube_url="https://youtu.be/abc",
                status=StatusProjeto.ERRO,
                transcricao_raw="a transcricao inteira",
                titulo_live="Live de teste",
            )
        )
        await db.commit()

    async def _get_db():
        async with sessoes() as db:
            yield db

    app = FastAPI()
    app.include_router(projetos_router.router, prefix="/api/projetos")
    app.dependency_overrides[get_db] = _get_db

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://teste") as cliente:
        resposta = await cliente.post("/api/projetos/p1/reiniciar-download")

    assert resposta.status_code == 404
    assert disparos == []
    async with sessoes() as db:
        projeto = await db.get(Projeto, "p1")
        assert projeto.status == StatusProjeto.ERRO
        assert projeto.transcricao_raw == "a transcricao inteira"
        assert projeto.titulo_live == "Live de teste"
