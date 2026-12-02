"""Migration 011 — marca as notas de sentimento que o Claude já deu (D-1270).

`sentimento_avaliado_em` distingue a nota do Claude da neutra por falta de sinal, e
`sentimento_likes`/`sentimento_comentarios` dizem com que números ela foi dada (RN-45).
As linhas de antes não têm a marca, e sem ela a primeira chamada que falhasse apagaria
a nota delas. Aqui ganham a data e os números do lote que as avaliou: era um só, o do
`fetched_at`, que regravava tudo junto.

A nota do Claude se reconhece pelos destaques ou por não ser a neutra (5,0). Uma nota
5,0 sem destaques fica de fora: é igual à da falta de sinal, e o próximo lote a
reavalia. Idempotente: só toca em linha sem data.
"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

_COLUNAS = {
    "fetched_at",
    "likes",
    "comentarios",
    "sentimento_score",
    "sentimento_destaques",
    "sentimento_avaliado_em",
    "sentimento_likes",
    "sentimento_comentarios",
}


async def upgrade(conn: AsyncConnection) -> None:
    linhas = (await conn.execute(text("PRAGMA table_info(live_candidatas)"))).fetchall()
    # Num banco cru (o teste do runner) a tabela ainda não existe.
    if not {linha[1] for linha in linhas} >= _COLUNAS:
        return
    await conn.execute(
        text(
            "UPDATE live_candidatas SET sentimento_avaliado_em = fetched_at,"
            " sentimento_likes = likes, sentimento_comentarios = comentarios"
            " WHERE sentimento_avaliado_em IS NULL"
            " AND (sentimento_destaques NOT IN ('', '[]') OR sentimento_score <> 5.0)"
        )
    )
