"""D-1270: a migration 011 data as notas de sentimento que o Claude já tinha dado.

Sem a data, a primeira chamada que falhasse depois da atualização apagaria a nota.
Roda pelo caminho do boot (`aplicar_migrations`), a partir de um banco na versão 10.
"""

from __future__ import annotations

from datetime import datetime

import pytest
from app.migrations import aplicar_migrations
from app.models import Base, LiveCandidata
from sqlalchemy import insert, select, text
from sqlalchemy.ext.asyncio import create_async_engine

LOTE = datetime(2026, 11, 30, 12, 0)
MAIS_VELHA = datetime(2026, 10, 1, 12, 0)


async def _migrar_da_versao_10(linhas: list[dict]) -> dict[str, tuple]:
    """Semeia, migra duas vezes e devolve (data, likes, comentários) da nota de cada uma."""
    tabela = LiveCandidata.__table__
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            for linha in linhas:
                await conn.execute(
                    insert(tabela).values(
                        id=linha["video_id"], fetched_at=LOTE, likes=50, comentarios=7, **linha
                    )
                )
            for _ in range(2):
                await conn.execute(text("PRAGMA user_version = 10"))
                await aplicar_migrations(conn)
            lidas = await conn.execute(
                select(
                    tabela.c.video_id,
                    tabela.c.sentimento_avaliado_em,
                    tabela.c.sentimento_likes,
                    tabela.c.sentimento_comentarios,
                )
            )
            return {linha[0]: tuple(linha[1:]) for linha in lidas.fetchall()}
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_so_a_nota_do_claude_ganha_a_marca_do_lote():
    marcas = await _migrar_da_versao_10(
        [
            {"video_id": "nota", "sentimento_score": 7.5, "sentimento_destaques": "[]"},
            {"video_id": "cinco", "sentimento_score": 5.0, "sentimento_destaques": '["x"]'},
            {"video_id": "neutra", "sentimento_score": 5.0, "sentimento_destaques": "[]"},
        ]
    )

    assert marcas == {
        "nota": (LOTE, 50, 7),
        "cinco": (LOTE, 50, 7),
        "neutra": (None, None, None),
    }


@pytest.mark.asyncio
async def test_marca_que_ja_existe_fica_como_esta():
    marcas = await _migrar_da_versao_10(
        [
            {
                "video_id": "nota",
                "sentimento_score": 7.5,
                "sentimento_destaques": "[]",
                "sentimento_avaliado_em": MAIS_VELHA,
                "sentimento_likes": 40,
                "sentimento_comentarios": 5,
            }
        ]
    )

    assert marcas == {"nota": (MAIS_VELHA, 40, 5)}


@pytest.mark.asyncio
async def test_banco_sem_a_tabela_nao_quebra():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as conn:
            await conn.execute(text("PRAGMA user_version = 10"))
            assert await aplicar_migrations(conn) >= 11
    finally:
        await engine.dispose()
