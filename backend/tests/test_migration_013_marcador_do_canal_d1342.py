"""RN-74: a migration 013 tira o `#seucanal` do que já estava gravado (D-1342).

Roda pelo caminho do boot, a partir de um banco na versão 12.
"""

from __future__ import annotations

import json

import pytest
from app.migrations import migrar_schema
from app.models import Base
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

_NO_AR = "https://youtu.be/abc"


async def _migrar(
    descricao: str, tags: str, *, publicado: str = "", vezes: int = 1
) -> tuple[str, str]:
    """A descrição e as tags de um corte antigo depois de `vezes` boots."""
    tabelas = Base.metadata.tables
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            await conn.execute(tabelas["projetos"].insert().values(id="p", youtube_url="u"))
            await conn.execute(
                tabelas["cortes"]
                .insert()
                .values(
                    id="c",
                    projeto_id="p",
                    numero=1,
                    titulo_proposto="t",
                    inicio_seg=0,
                    fim_seg=1,
                    youtube_url_publicado=publicado,
                )
            )
            await conn.execute(
                tabelas["metadados_cortes"]
                .insert()
                .values(id="m", corte_id="c", descricao_youtube=descricao, tags_youtube=tags)
            )
            for _ in range(vezes):
                await conn.execute(text("PRAGMA user_version = 12"))
                assert await migrar_schema(conn) >= 13
            lido = await conn.execute(
                text("SELECT descricao_youtube, tags_youtube FROM metadados_cortes")
            )
            linha = lido.one()
            return linha[0], linha[1]
    finally:
        await engine.dispose()


@pytest.mark.asyncio
@pytest.mark.parametrize("vezes", [1, 2])
async def test_corte_por_publicar_perde_o_marcador_e_mantem_o_resto(vezes):
    descricao, tags = await _migrar(
        "Sinopse.\n\n#seucanal #política #hegel", '["seucanal", "política"]', vezes=vezes
    )
    assert descricao == "Sinopse.\n\n#política #hegel"
    assert json.loads(tags) == ["política"]


@pytest.mark.asyncio
async def test_a_descricao_ja_no_ar_fica_e_as_tags_saem():
    # As tags ainda viram hashtag no TikTok e nos shorts do corte publicado.
    descricao, tags = await _migrar("Oi.\n\n#seucanal #a", '["seucanal", "a"]', publicado=_NO_AR)
    assert descricao == "Oi.\n\n#seucanal #a"
    assert json.loads(tags) == ["a"]


@pytest.mark.asyncio
async def test_parecido_nao_e_o_marcador_e_json_quebrado_fica():
    gravado = ("Veja #seucanalfavorito", "[seucanal")
    assert await _migrar(*gravado) == gravado
