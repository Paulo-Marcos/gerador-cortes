"""Migration 012 — a passagem guardada ganha o título da live (RN-60).

A passagem copia o que precisa porque sobrevive à exclusão da live, e o título era o que
faltava. A coluna vem da reconciliação do modelo; aqui as passagens de antes recebem o
título do projeto do mesmo vídeo, quando ele ainda está no app. Sem projeto, fica vazio.

Idempotente: só toca em passagem sem título.
"""

from __future__ import annotations

from app.domain.compartilhado.erros import PedidoInvalido
from app.domain.compartilhado.url_do_youtube import id_do_video
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection


async def upgrade(conn: AsyncConnection) -> None:
    # Num banco cru (o teste do runner) as tabelas ainda não existem.
    if not await _tem(conn, "passagens_guardadas", {"video_id", "titulo_da_live"}):
        return
    if not await _tem(conn, "projetos", {"youtube_url", "titulo_live"}):
        return
    projetos = await conn.execute(
        text("SELECT youtube_url, titulo_live FROM projetos WHERE titulo_live <> ''")
    )
    for url, titulo in projetos.fetchall():
        try:
            video_id = id_do_video(url or "")
        except PedidoInvalido:
            continue  # sem o id do vídeo, nada pôde ser guardado desta live
        await conn.execute(
            text(
                "UPDATE passagens_guardadas SET titulo_da_live = :titulo"
                " WHERE video_id = :video_id AND titulo_da_live = ''"
            ),
            {"titulo": titulo, "video_id": video_id},
        )


async def _tem(conn: AsyncConnection, tabela: str, colunas: set[str]) -> bool:
    linhas = (await conn.execute(text(f"PRAGMA table_info({tabela})"))).fetchall()
    return {linha[1] for linha in linhas} >= colunas
