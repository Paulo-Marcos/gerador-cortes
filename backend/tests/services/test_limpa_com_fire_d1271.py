"""D-1271 (RN-15): a live limpa com Fire pendente sai marcada como limpa.

A Biblioteca decide por `arquivos_limpos` e `fires_pendentes`: se o Fire guardado
deixasse a live "não limpa", a regra da tela olharia para o sinal errado.
"""

import pytest
import pytest_asyncio
from app.models import Base, Corte, Projeto
from app.services import listagem_de_projetos as listagem_module
from app.services import media_retention as media_retention_module
from app.services import projeto as projeto_module
from app.services.projeto import ProjetoService
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool


@pytest_asyncio.fixture
async def session_factory():
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    await engine.dispose()


@pytest.fixture
def raiz(monkeypatch, tmp_path):
    from app.core import channel_paths

    for modulo in (projeto_module, media_retention_module, listagem_module, channel_paths):
        monkeypatch.setattr(modulo, "projetos_dir", lambda: tmp_path)
    return tmp_path


@pytest.mark.asyncio
@pytest.mark.parametrize(("fire", "pendentes"), [(True, 1), (False, 0)])
async def test_limpar_marca_limpa_mesmo_guardando_o_fire(
    session_factory, raiz, monkeypatch, fire, pendentes
):
    monkeypatch.setattr(listagem_module, "AsyncSessionLocal", session_factory)
    corte_dir = raiz / "p1" / "cortes" / "c1"
    corte_dir.mkdir(parents=True)
    bruto = corte_dir / "clip_raw_1.mkv"
    bruto.write_bytes(b"x" * 1024)
    async with session_factory() as db:
        db.add(Projeto(id="p1", youtube_url="u", titulo_live="t", canal_origem="c"))
        db.add(
            Corte(id="c1", projeto_id="p1", numero=1, is_fire=fire, arquivo_clip_path=str(bruto))
        )
        await db.commit()

    async with session_factory() as db:
        await ProjetoService.limpar_arquivos_projeto("p1", db)

    [item] = await listagem_module.listar_projetos()
    assert item["arquivos_limpos"]
    assert item["fires_pendentes"] == pendentes
