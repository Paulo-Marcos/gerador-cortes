"""O `seucanal` do molde editorial nunca chega à descrição do vídeo (D-1342, RN-74).

O molde de metadados mandava a IA pôr `seucanal` como primeira hashtag, com um "troque
pelo identificador da sua série" que ninguém trocou: todo vídeo saía com `#seucanal`.
O corpo da skill mora no banco de cada canal, então corrigir o molde não bastava.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import pytest_asyncio
from app.domain.corte.hashtag_do_canal import MARCADOR_DO_CANAL
from app.models import Base, Corte, MetadadoCorte, Projeto
from app.services import metadados as metadados_module
from app.services.metadados import MetadadosService
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool


@pytest_asyncio.fixture
async def fabrica(monkeypatch):
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(metadados_module, "AsyncSessionLocal", factory)
    async with factory() as db:
        db.add(Projeto(id="p1", titulo_live="Live", youtube_url="https://youtu.be/abc"))
        db.add(
            Corte(
                id="c1",
                projeto_id="p1",
                numero=1,
                titulo_proposto="Proposto",
                inicio_seg=0,
                fim_seg=60,
            )
        )
        await db.commit()
    yield factory
    await engine.dispose()


async def _gravar(monkeypatch, fabrica, nome: str, resposta: dict) -> tuple[str, list[str]]:
    """A última linha da descrição e as tags, depois de gravar a resposta da IA."""
    monkeypatch.setattr(
        metadados_module.channels,
        "identidade_do_canal_ativo",
        # O handle da PROD é outro nome: quem assina a hashtag é o nome do canal.
        lambda: SimpleNamespace(nome=nome, handle="@OutroHandle"),
    )
    await MetadadosService.substituir_resultado_meta("c1", {"sinopse": "Sinopse.", **resposta})
    async with fabrica() as db:
        meta = (await db.execute(select(MetadadoCorte))).scalar_one()
    return meta.descricao_youtube.splitlines()[-1], json.loads(meta.tags_youtube)


@pytest.mark.asyncio
async def test_o_marcador_vira_o_nome_do_canal(monkeypatch, fabrica):
    ultima, tags = await _gravar(
        monkeypatch,
        fabrica,
        "@ateuinforma",
        {"hashtags": ["seucanal", "politica", "hegel"], "tags": ["hegel", "seu canal"]},
    )
    assert ultima == "#ateuinforma #politica #hegel"
    assert tags == ["hegel", "ateuinforma"]


@pytest.mark.asyncio
@pytest.mark.parametrize("nome", ["", "Seu Canal"])
async def test_canal_sem_nome_proprio_fica_sem_a_hashtag(monkeypatch, fabrica, nome):
    ultima, tags = await _gravar(
        monkeypatch, fabrica, nome, {"hashtags": ["#SeuCanal", "politica"]}
    )
    assert ultima == "#politica"
    assert tags == ["politica"]


def test_o_molde_pede_o_marcador_que_o_app_troca():
    # Se um dos dois mudar sozinho, o nome de exemplo volta a sair no vídeo.
    raiz = Path(__file__).resolve().parents[3]
    molde = raiz / "examples" / "instance.example" / "editorial" / "metadados.md"
    posicao_1 = molde.read_text(encoding="utf-8").split("**Posição 1")[1].split("**Posição 2")[0]
    assert f"`{MARCADOR_DO_CANAL}`" in posicao_1
    assert "troque" not in posicao_1
