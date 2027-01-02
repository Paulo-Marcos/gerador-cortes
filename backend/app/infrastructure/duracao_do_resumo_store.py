"""A duração que o canal pediu no último resumo de live, no `settings.db` (RN-93).

Linha ausente é o canal que nunca pediu, e quem lê usa a de fábrica.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

_ESPERA_PELO_BANCO_MS = 30_000

_DDL = """
    CREATE TABLE IF NOT EXISTS duracao_do_resumo (
        channel_id TEXT PRIMARY KEY,
        min_min INTEGER NOT NULL,
        max_min INTEGER NOT NULL
    )
"""


def _conectar(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(f"PRAGMA busy_timeout={_ESPERA_PELO_BANCO_MS}")
    conn.execute(_DDL)
    return conn


def ler(db_path: Path, channel_id: str) -> tuple[int, int] | None:
    """O mínimo e o máximo gravados, em minutos, ou None se o canal nunca escolheu."""
    conn = _conectar(db_path)
    try:
        linha = conn.execute(
            "SELECT min_min, max_min FROM duracao_do_resumo WHERE channel_id = ?", (channel_id,)
        ).fetchone()
    finally:
        conn.close()
    return (linha[0], linha[1]) if linha else None


def gravar(db_path: Path, channel_id: str, *, min_min: int, max_min: int) -> None:
    conn = _conectar(db_path)
    try:
        conn.execute(
            "INSERT INTO duracao_do_resumo (channel_id, min_min, max_min) VALUES (?, ?, ?) "
            "ON CONFLICT(channel_id) DO UPDATE SET "
            "min_min = excluded.min_min, max_min = excluded.max_min",
            (channel_id, min_min, max_min),
        )
        conn.commit()
    finally:
        conn.close()
