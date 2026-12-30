"""RN-33: a capa do short herda o estilo do prompt da capa do corte, mas não o nome provisório."""

import json

import pytest
import pytest_asyncio
from app.models import Base, Corte, MetadadoCorte, Projeto, Short
from app.services import capa_short
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool


@pytest_asyncio.fixture
async def banco(monkeypatch):
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(capa_short, "AsyncSessionLocal", factory)
    yield factory
    await engine.dispose()


async def _referencia(banco, titulo_do_corte: str, prompt: str) -> str:
    fala = [{"start": 0.0, "end": 5.0, "text": "a conta dos juros não fecha"}]
    async with banco() as db:
        db.add(Projeto(id="p1", youtube_url="https://youtu.be/x"))
        db.add(
            Corte(
                id="c1",
                projeto_id="p1",
                numero=3,
                titulo_proposto=titulo_do_corte,
                fim_seg=60.0,
                transcricao_final=json.dumps(fala),
            )
        )
        db.add(MetadadoCorte(id="m1", corte_id="c1", prompt_thumbnail=prompt))
        db.add(Short(id="s1", corte_id="c1", numero=1, titulo_sugerido="O juro", fim_seg=30.0))
        await db.commit()
    return (await capa_short.montar_contexto_da_capa("s1")).prompt_thumbnail


@pytest.mark.parametrize(
    ("titulo_do_corte", "prompt"),
    [
        ("[Desvio #4] Trecho manual", 'yellow light, headline "TRECHO MANUAL"'),
        ("Corte manual #3", 'yellow light, headline "CORTE MANUAL #3"'),
    ],
)
@pytest.mark.asyncio
async def test_o_prompt_antigo_com_o_rotulo_nao_serve_de_referencia(banco, titulo_do_corte, prompt):
    assert await _referencia(banco, titulo_do_corte, prompt) == ""


@pytest.mark.parametrize(
    ("titulo_do_corte", "prompt"),
    [
        ("A conta dos juros", 'yellow light, headline "A CONTA NÃO FECHA"'),
        # A manchete veio do título de verdade.
        ("Trecho manual do carro", 'yellow light, headline "TRECHO MANUAL DO CARRO"'),
    ],
)
@pytest.mark.asyncio
async def test_o_prompt_de_verdade_segue_de_referencia(banco, titulo_do_corte, prompt):
    assert await _referencia(banco, titulo_do_corte, prompt) == prompt
