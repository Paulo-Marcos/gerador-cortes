"""O ritmo de leitura das cenas de cada canal, no `settings.db` (D-1338).

Linha ausente é o canal nunca configurado, e quem lê completa com o padrão do domínio:
o banco não guarda o que ninguém escolheu.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

_ESPERA_PELO_BANCO_MS = 30_000

_DDL = """
    CREATE TABLE IF NOT EXISTS ritmo_das_cenas (
        channel_id TEXT PRIMARY KEY,
        palavras_por_minuto INTEGER NOT NULL,
        tempo_maximo_seg INTEGER NOT NULL
    )
"""


def _conectar(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(f"PRAGMA busy_timeout={_ESPERA_PELO_BANCO_MS}")
    conn.execute(_DDL)
    return conn


def ler(db_path: Path, channel_id: str) -> dict | None:
    """O ritmo gravado do canal, ou None se ele nunca foi configurado."""
    conn = _conectar(db_path)
    try:
        row = conn.execute(
            "SELECT palavras_por_minuto, tempo_maximo_seg FROM ritmo_das_cenas "
            "WHERE channel_id = ?",
            (channel_id,),
        ).fetchone()
    finally:
        conn.close()
    return dict(row) if row is not None else None


def gravar(
    db_path: Path, channel_id: str, *, palavras_por_minuto: int, tempo_maximo_seg: int
) -> None:
    """Grava (UPSERT) o ritmo do canal. Escrita idempotente."""
    conn = _conectar(db_path)
    try:
        conn.execute(
            "INSERT INTO ritmo_das_cenas (channel_id, palavras_por_minuto, tempo_maximo_seg) "
            "VALUES (?, ?, ?) ON CONFLICT(channel_id) DO UPDATE SET "
            "palavras_por_minuto = excluded.palavras_por_minuto, "
            "tempo_maximo_seg = excluded.tempo_maximo_seg",
            (channel_id, palavras_por_minuto, tempo_maximo_seg),
        )
        conn.commit()
    finally:
        conn.close()
