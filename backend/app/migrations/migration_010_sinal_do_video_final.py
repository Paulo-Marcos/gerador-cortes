"""Migration 010 — o `is_pos_producao` passa a dizer "tem vídeo final agora" (D-1223).

Até aqui o fim do render ligava o sinal e nada o desligava: o corte limpo
(RN-15), riscado, juntado ou publicado em todos os destinos (RN-16) seguia em 1
sem o `upload_ready/video.mp4`. A correção cobre os gestos novos; esta migration
acerta os cortes de antes, zerando o sinal só onde o arquivo não existe.

Ela nunca acende e não toca na publicação, então o corte no ar segue "Pronto" no
mapa. Um zero errado se corrige sozinho: a leitura da API devolve 1 quando acha o
arquivo (`routers/cortes_helpers.py`). Idempotente.
"""

from __future__ import annotations

from app.core.channel_paths import projetos_dir
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection


async def _colunas_de_cortes(conn: AsyncConnection) -> set[str]:
    linhas = (await conn.execute(text("PRAGMA table_info(cortes)"))).fetchall()
    return {linha[1] for linha in linhas}


async def upgrade(conn: AsyncConnection) -> None:
    # Num banco cru (o teste do runner) a tabela ainda não existe.
    if not {"id", "projeto_id", "is_pos_producao"} <= await _colunas_de_cortes(conn):
        return
    ligados = await conn.execute(
        text("SELECT id, projeto_id FROM cortes WHERE is_pos_producao <> 0")
    )
    # O banco do canal mora em `projetos_dir()`, ao lado das pastas dos projetos.
    raiz = projetos_dir()
    sem_video = [
        {"id": corte_id}
        for corte_id, projeto_id in ligados.fetchall()
        if not (raiz / projeto_id / "cortes" / corte_id / "upload_ready" / "video.mp4").is_file()
    ]
    if sem_video:
        await conn.execute(text("UPDATE cortes SET is_pos_producao = 0 WHERE id = :id"), sem_video)
