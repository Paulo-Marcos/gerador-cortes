"""O arquivo de metadados que acompanha o vídeo pronto (D-719)."""

import json

import pytest
import pytest_asyncio
from app.models import Base, Corte, MetadadoCorte, Projeto
from app.services import export_processamento as modulo
from app.services.export import ExportService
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
    fabrica = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(modulo, "AsyncSessionLocal", fabrica)
    async with fabrica() as db:
        db.add(Projeto(id="p1", youtube_url="u"))
        db.add(Corte(id="c1", projeto_id="p1", numero=1))
        await db.commit()
    yield fabrica
    await engine.dispose()


@pytest.mark.asyncio
async def test_metadados_txt_prontos_para_o_studio(banco, tmp_path):
    async with banco() as db:
        db.add(
            MetadadoCorte(
                id="m1",
                corte_id="c1",
                titulo_youtube="Título",
                descricao_youtube="Descrição",
                tags_youtube=json.dumps(["a", "b"]),
            )
        )
        await db.commit()

    await ExportService._gerar_metadados_txt("c1", tmp_path)

    assert (tmp_path / "metadados.txt").read_text(encoding="utf-8") == (
        "=== TÍTULO ===\nTítulo\n\n=== DESCRIÇÃO ===\nDescrição\n\n=== TAGS ===\na, b\n"
    )


@pytest.mark.asyncio
async def test_sem_metadado_nao_escreve_arquivo(banco, tmp_path):
    await ExportService._gerar_metadados_txt("c1", tmp_path)

    assert not (tmp_path / "metadados.txt").exists()
