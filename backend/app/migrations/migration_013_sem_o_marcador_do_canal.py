"""Migration 013 — tira o `#seucanal` do que já está gravado (D-1342, RN-74).

O molde editorial punha `seucanal` como primeira hashtag. A gravação passou a trocá-lo
pelo nome do canal; aqui saem os que entraram antes. As tags são limpas em todos os
cortes, porque viram hashtag no TikTok e nos shorts. A descrição, só nos que não foram
ao YouTube: na publicada, o banco conta o que está no ar.

Idempotente: só toca em linha que ainda tem o marcador.
"""

from __future__ import annotations

import json
import re

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

_NA_DESCRICAO = re.compile(r"#seucanal\b[ \t]*", re.IGNORECASE)


async def upgrade(conn: AsyncConnection) -> None:
    # Num banco cru (o teste do runner) as tabelas ainda não existem.
    if not await _tem(conn, "metadados_cortes", {"corte_id", "descricao_youtube", "tags_youtube"}):
        return
    if not await _tem(conn, "cortes", {"id", "youtube_url_publicado"}):
        return
    linhas = await conn.execute(
        text(
            "SELECT m.id, m.descricao_youtube, m.tags_youtube, c.youtube_url_publicado"
            " FROM metadados_cortes m LEFT JOIN cortes c ON c.id = m.corte_id"
            " WHERE m.descricao_youtube LIKE '%seucanal%' OR m.tags_youtube LIKE '%seucanal%'"
        )
    )
    for id_, descricao, tags, publicado in linhas.fetchall():
        limpa = descricao if publicado else _NA_DESCRICAO.sub("", descricao or "").rstrip()
        await conn.execute(
            text(
                "UPDATE metadados_cortes SET descricao_youtube = :descricao,"
                " tags_youtube = :tags WHERE id = :id"
            ),
            {"descricao": limpa, "tags": _sem_o_marcador(tags), "id": id_},
        )


def _sem_o_marcador(tags: str | None) -> str | None:
    try:
        lista = json.loads(tags or "[]")
    except ValueError:
        return tags
    if not isinstance(lista, list):
        return tags
    ficam = [tag for tag in lista if str(tag).lstrip("#").lower() != "seucanal"]
    return json.dumps(ficam, ensure_ascii=False)


async def _tem(conn: AsyncConnection, tabela: str, colunas: set[str]) -> bool:
    linhas = (await conn.execute(text(f"PRAGMA table_info({tabela})"))).fetchall()
    return {linha[1] for linha in linhas} >= colunas
