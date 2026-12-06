"""D-1278: reabrir o Fire de uma live limpa não solta nem o que o Fire não guarda.

O teste de reabrir em `test_fire_finalizado_live_limpa_d1278.py` só semeia o
que o Fire pendente protege (bruto e camada do short), então passava mesmo se a
soltura ignorasse o carimbo de finalizado (achado da auditoria do PR #524). O
overlay é o contrário: num Fire em aberto o `limpar_corte` o levaria. Ele só fica
de pé se reabrir não disparar a soltura.
"""

import pytest
import pytest_asyncio
from app.models import Base, Corte, Projeto
from app.services import media_retention as media_retention_module
from app.services import shorts as servico
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool


@pytest_asyncio.fixture
async def fabrica(monkeypatch, tmp_path):
    from app.core import channel_paths

    monkeypatch.setattr(channel_paths, "projetos_dir", lambda: tmp_path)
    monkeypatch.setattr(media_retention_module, "projetos_dir", lambda: tmp_path)
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(servico, "AsyncSessionLocal", factory)
    yield factory
    await engine.dispose()


@pytest.mark.asyncio
async def test_reabrir_o_fire_de_live_limpa_mantem_o_overlay(fabrica, tmp_path):
    overlay = tmp_path / "p1" / "cortes" / "c1" / "overlays" / "chunk_0.mov"
    overlay.parent.mkdir(parents=True)
    overlay.write_bytes(b"x" * 1024)
    async with fabrica() as db:
        db.add(Projeto(id="p1", youtube_url="u", titulo_live="t", arquivos_limpos=True))
        db.add(Corte(id="c1", projeto_id="p1", numero=1, is_fire=True))
        await db.commit()

    await servico.marcar_finalizado("c1", False)

    assert overlay.exists()


@pytest.mark.asyncio
async def test_finalizar_o_fire_de_live_limpa_leva_o_overlay(fabrica, tmp_path):
    """Controle: o mesmo overlay sai quando o Fire finaliza (a soltura roda)."""
    overlay = tmp_path / "p1" / "cortes" / "c1" / "overlays" / "chunk_0.mov"
    overlay.parent.mkdir(parents=True)
    overlay.write_bytes(b"x" * 1024)
    async with fabrica() as db:
        db.add(Projeto(id="p1", youtube_url="u", titulo_live="t", arquivos_limpos=True))
        db.add(Corte(id="c1", projeto_id="p1", numero=1, is_fire=True))
        await db.commit()

    await servico.marcar_finalizado("c1", True)

    assert not overlay.exists()
