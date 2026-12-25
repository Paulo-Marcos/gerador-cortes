"""O short sem as cenas: o que saiu não volta, e o que dividia código com elas fica.

As cenas do short (gancho, número, citação e chamada em cartões) saíram do app. Os
bancos existentes ainda têm a coluna `cenas_remotion` preenchida, e o recorte da fala
que nasceu com elas segue servindo ao gancho.
"""

import json

import pytest
import pytest_asyncio
from app.infrastructure import claude_cli_client
from app.main import app
from app.models import Base, Corte, Projeto, Short
from app.routers import shorts as router_mod
from app.services import shorts as shorts_store
from app.services.canal import editorial_scaffolds, editorial_skills
from fastapi import FastAPI
from fastapi.testclient import TestClient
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
    monkeypatch.setattr(shorts_store, "AsyncSessionLocal", factory)

    async with factory() as db:
        db.add(Projeto(id="p1", youtube_url="http://x", transcricao_raw="[]"))
        db.add(
            Corte(
                id="c1",
                projeto_id="p1",
                numero=1,
                titulo_proposto="Titulo",
                inicio_seg=0.0,
                fim_seg=120.0,
                transcricao_final=json.dumps(
                    [
                        {"start": 0.0, "fim": 8.0, "texto": "abertura que fica de fora"},
                        {"start": 10.0, "fim": 18.0, "texto": "o dado importante"},
                    ]
                ),
            )
        )
        db.add(
            Short(
                id="s1",
                corte_id="c1",
                numero=1,
                inicio_seg=10.0,
                fim_seg=30.0,
                # Como a versão antiga gravou.
                cenas_remotion=json.dumps([{"tipo": "hook", "inicio": 0, "fim": 2, "texto": "oi"}]),
            )
        )
        await db.commit()
    yield factory
    await engine.dispose()


@pytest.fixture
def cliente(banco) -> TestClient:
    aplicacao = FastAPI()
    aplicacao.include_router(router_mod.router, prefix="/api/shorts")
    return TestClient(aplicacao)


def test_as_rotas_das_cenas_do_short_nao_existem():
    caminhos = app.openapi()["paths"]

    assert [c for c in caminhos if c.startswith("/api/shorts/") and "/cenas" in c] == []
    assert "/api/shorts/{short_id}/ganchos" in caminhos


def test_a_skill_e_o_scaffold_das_cenas_do_short_sairam_do_catalogo():
    assert "cenas-short-expert" not in [c.key for c in editorial_skills.catalogo()]
    assert "cenas-short" not in [c.key for c in editorial_scaffolds.catalogo()]


def test_short_com_cenas_da_versao_antiga_continua_abrindo(cliente):
    resposta = cliente.get("/api/shorts/corte/c1")

    assert resposta.status_code == 200
    (short,) = resposta.json()["shorts"]
    assert short["id"] == "s1"
    assert "cenas" not in short


def test_o_gancho_le_so_a_fala_do_trecho_no_relogio_do_short(cliente, monkeypatch):
    """O segundo 10 do bruto é o segundo ZERO do short."""
    prompts = []

    async def _gerar(prompt, **_):
        prompts.append(prompt)
        return "o juro trabalha contra voce"

    monkeypatch.setattr(claude_cli_client, "generate_text", _gerar)
    monkeypatch.setattr(
        editorial_skills,
        "resolver_skill",
        lambda key, **_: editorial_skills.SkillResolvida(
            key=key, corpo="expertise", modelo="sonnet", thinking_tokens=0, timeout=60.0, lentes=[]
        ),
    )
    monkeypatch.setattr(
        editorial_scaffolds,
        "resolver_scaffold",
        lambda key, **_: editorial_scaffolds._default_scaffold(
            editorial_scaffolds._exigir_catalogo(key)
        ),
    )

    assert cliente.post("/api/shorts/s1/ganchos").status_code == 200

    assert "[00:00] o dado importante" in prompts[0]
    assert "abertura que fica de fora" not in prompts[0]
