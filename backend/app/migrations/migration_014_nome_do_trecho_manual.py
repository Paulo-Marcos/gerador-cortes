"""Migration 014 — o short manual que já tem post passa a se chamar pelo título dele (RN-91).

A gravação do post já troca o rótulo "Trecho manual #N"; aqui entram os que ganharam o
post antes disso. O nome que o operador digitou não é tocado.

Idempotente: só muda linha que ainda tem o rótulo.
"""

from __future__ import annotations

from app.domain.short.titulo_short import nome_depois_do_post
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection


async def upgrade(conn: AsyncConnection) -> None:
    # Num banco cru (o teste do runner) as tabelas ainda não existem.
    if not await _tem(conn, "shorts", {"id", "titulo_sugerido"}):
        return
    if not await _tem(conn, "metadados_shorts", {"short_id", "titulo_youtube"}):
        return
    linhas = await conn.execute(
        text(
            "SELECT s.id, s.titulo_sugerido, m.titulo_youtube"
            " FROM shorts s JOIN metadados_shorts m ON m.short_id = s.id"
            " WHERE s.titulo_sugerido LIKE '%trecho manual%' AND m.titulo_youtube <> ''"
        )
    )
    for id_, nome, titulo_do_post in linhas.fetchall():
        novo = nome_depois_do_post(nome, titulo_do_post)
        if novo != nome:
            await conn.execute(
                text("UPDATE shorts SET titulo_sugerido = :nome WHERE id = :id"),
                {"nome": novo, "id": id_},
            )


async def _tem(conn: AsyncConnection, tabela: str, colunas: set[str]) -> bool:
    linhas = (await conn.execute(text(f"PRAGMA table_info({tabela})"))).fetchall()
    return {linha[1] for linha in linhas} >= colunas
