"""RN-60: a migration 012 dá o título da live às passagens guardadas antes de ele existir.

Roda pelo caminho do boot, a partir de um banco na versão 11 e sem a coluna.
"""

from __future__ import annotations

import pytest
from app.migrations import migrar_schema
from app.models import Base
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

_VIDEO = "abcdefghijk"


async def _migrar_banco_antigo(projetos: list[tuple[str, str]], *, vezes: int = 1) -> str:
    """O título que a passagem guardada antes da coluna tem depois de `vezes` boots."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            await conn.execute(text("ALTER TABLE passagens_guardadas DROP COLUMN titulo_da_live"))
            for i, (url, titulo) in enumerate(projetos):
                await conn.execute(
                    Base.metadata.tables["projetos"]
                    .insert()
                    .values(id=f"p{i}", youtube_url=url, titulo_live=titulo)
                )
            await conn.execute(text("INSERT INTO temas VALUES ('t', 'Platão', 'platao', '2026')"))
            await conn.execute(
                text(
                    "INSERT INTO passagens_guardadas (id, tema_id, video_id, url_da_live,"
                    " data_da_live, inicio_seg, fim_seg, fala, anotacao, criado_em)"
                    f" VALUES ('a', 't', '{_VIDEO}', 'u', '', 1, 2, '', '', '2026')"
                )
            )
            for _ in range(vezes):
                await conn.execute(text("PRAGMA user_version = 11"))
                assert await migrar_schema(conn) >= 12
            lido = await conn.execute(text("SELECT titulo_da_live FROM passagens_guardadas"))
            return lido.scalar_one()
    finally:
        await engine.dispose()


@pytest.mark.asyncio
@pytest.mark.parametrize("vezes", [1, 2])
async def test_com_o_projeto_no_app_a_passagem_ganha_o_titulo(vezes):
    outra = ("https://youtu.be/outrovideo1", "Outra live")
    quebrada = ("nao-e-youtube", "Sem vídeo")
    # Escrita de outro jeito: o que liga é o id do vídeo, não o texto do endereço.
    certa = (f"https://www.youtube.com/live/{_VIDEO}?si=x", "Platão ao vivo")
    assert await _migrar_banco_antigo([outra, quebrada, certa], vezes=vezes) == "Platão ao vivo"


@pytest.mark.asyncio
async def test_sem_o_projeto_o_titulo_fica_vazio():
    assert await _migrar_banco_antigo([]) == ""


@pytest.mark.asyncio
async def test_titulo_ja_gravado_nao_e_trocado():
    baixada_duas_vezes = [(_VIDEO, "O primeiro"), (_VIDEO, "O segundo")]
    assert await _migrar_banco_antigo(baixada_duas_vezes, vezes=2) == "O primeiro"
