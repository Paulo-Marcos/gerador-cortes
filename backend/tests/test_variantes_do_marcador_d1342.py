"""As outras grafias do `seucanal` também saem do que está gravado (D-1342).

A migration 013 roda uma vez só, e reconhecia apenas `seucanal` exato: um "seu canal"
nas tags ainda virava `#seucanal` no TikTok, no Instagram e nos shorts.
"""

from __future__ import annotations

import json

import pytest
from app.domain.compartilhado.plataforma import Plataforma
from app.domain.corte.hashtag_do_canal import trocar_marcador_do_canal
from app.domain.publicacao.publicacao import MetadadosBase, adaptar
from app.migrations import migration_013_sem_o_marcador_do_canal as migration_013
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine


async def _limpar(descricao: str | None, tags: str | None) -> tuple[str | None, str | None]:
    """A descrição e as tags de um corte por publicar, depois da migration."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as conn:
            await conn.execute(text("CREATE TABLE cortes (id TEXT, youtube_url_publicado TEXT)"))
            await conn.execute(
                text(
                    "CREATE TABLE metadados_cortes"
                    " (id TEXT, corte_id TEXT, descricao_youtube TEXT, tags_youtube TEXT)"
                )
            )
            await conn.execute(text("INSERT INTO cortes VALUES ('c', '')"))
            await conn.execute(
                text("INSERT INTO metadados_cortes VALUES ('m', 'c', :descricao, :tags)"),
                {"descricao": descricao, "tags": tags},
            )
            await migration_013.upgrade(conn)
            lido = await conn.execute(
                text("SELECT descricao_youtube, tags_youtube FROM metadados_cortes")
            )
            linha = lido.one()
            return linha[0], linha[1]
    finally:
        await engine.dispose()


@pytest.mark.asyncio
@pytest.mark.parametrize("tag", ["seu canal", "Seu Canal", "@seucanal", "seu-canal", "#SeuCanal"])
async def test_toda_grafia_do_marcador_sai_das_tags_e_da_descricao(tag):
    descricao, tags = await _limpar(f"Oi.\n\n#{tag} #hegel", json.dumps([tag, "hegel"]))
    assert descricao == "Oi.\n\n#hegel"
    publicadas = adaptar(MetadadosBase("t", hashtags=json.loads(tags or "")), Plataforma.TIKTOK)
    assert publicadas.hashtags == ["#hegel"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "descricao, tags",
    [
        ("Inscreva-se no seu canal favorito. #seucanalfavorito", '["seu canal favorito"]'),
        ("Seu canal de política", '[ "hegel" ]'),
        (None, '["hegel"]'),
    ],
)
async def test_texto_que_so_se_parece_fica_como_estava(descricao, tags):
    assert await _limpar(descricao, tags) == (descricao, tags)


def test_o_nome_do_canal_entra_uma_vez_so_em_qualquer_grafia():
    assert trocar_marcador_do_canal(["seucanal", "AteuInforma", "hegel"], "@ateuinforma") == [
        "ateuinforma",
        "hegel",
    ]
    assert trocar_marcador_do_canal(["AteuInforma", "seucanal"], "@ateuinforma") == ["AteuInforma"]
