"""D-1146 (DIRECAO §7.11): a capa do corte na linha "Agora" da gaveta.

O inventário da fila global (`coletar_descritos`) leva o `thumbnail_path` do
metadado do corte, o mesmo caminho que o resto do app resolve em `/videos/…`.
Sem capa ainda, ou job do projeto inteiro: `None`, e a tela mostra o vazio.
"""

from __future__ import annotations

import pytest
import pytest_asyncio
from app.core.tarefas_ativas import TarefasAtivas
from app.models import Base, Corte, MetadadoCorte, Projeto
from app.services.jobs_globais import JobsGlobais
from app.services.render.render_progress import RenderProgressStore
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool


@pytest.fixture(autouse=True)
def _stores_limpos():
    JobsGlobais.resetar()
    RenderProgressStore._progress.clear()
    TarefasAtivas.limpar()
    yield
    JobsGlobais.resetar()
    RenderProgressStore._progress.clear()
    TarefasAtivas.limpar()


@pytest_asyncio.fixture
async def db():
    """Uma live com dois cortes: o 7 tem capa, o 8 ainda não."""
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as sessao:
        sessao.add(Projeto(id="proj-1", youtube_url="http://y/1", titulo_live="LIVE 265"))
        sessao.add(Corte(id="corte-7", projeto_id="proj-1", numero=7))
        sessao.add(Corte(id="corte-8", projeto_id="proj-1", numero=8))
        sessao.add(
            MetadadoCorte(
                id="meta-7", corte_id="corte-7", thumbnail_path="cortes/corte-7/thumb.jpg"
            )
        )
        await sessao.commit()
        yield sessao
    await engine.dispose()


@pytest.mark.asyncio
async def test_o_render_do_corte_leva_a_capa(db):
    RenderProgressStore.start("corte-7")

    (descrito,) = await JobsGlobais.coletar_descritos(db)

    assert descrito["thumbnail_path"] == "cortes/corte-7/thumb.jpg"


@pytest.mark.asyncio
async def test_corte_sem_capa_vem_sem_capa(db):
    RenderProgressStore.start("corte-8")

    (descrito,) = await JobsGlobais.coletar_descritos(db)

    assert descrito["thumbnail_path"] is None


@pytest.mark.asyncio
async def test_job_do_projeto_inteiro_vem_sem_capa(db):
    TarefasAtivas.iniciar(
        "task:ingestao-proj-1", tipo="ingestao", etapa="Baixando", projeto_id="proj-1"
    )

    (descrito,) = await JobsGlobais.coletar_descritos(db)

    assert descrito["corte_id"] == ""
    assert descrito["thumbnail_path"] is None
