"""As escolhas de IA do canal: o modelo de cada faixa (D-924) e a IA de cada etapa (RN-89).

Duas tabelas pequenas no `settings.db`, ao lado das de `settings_store` — que já
passou do tamanho que a catraca aceita (D-771), o mesmo motivo do
`navegador_do_robo_store`. Cada uma guarda um JSON parcial: só o que o operador
tirou do padrão.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Literal

Tabela = Literal["modelos_ia", "ia_por_etapa"]

_ESPERA_PELO_BANCO_MS = 30_000

_DDL = """
    CREATE TABLE IF NOT EXISTS {tabela} (
        channel_id TEXT PRIMARY KEY,
        escolhas_json TEXT NOT NULL
    )
"""


def _conectar(db_path: Path, tabela: Tabela) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(f"PRAGMA busy_timeout={_ESPERA_PELO_BANCO_MS}")
    conn.execute(_DDL.format(tabela=tabela))
    return conn


def ler(db_path: Path, channel_id: str, tabela: Tabela = "modelos_ia") -> dict:
    """O que o canal gravou, ou {} se nunca mexeu (ou o JSON estragou)."""
    conn = _conectar(db_path, tabela)
    try:
        row = conn.execute(
            f"SELECT escolhas_json FROM {tabela} WHERE channel_id = ?", (channel_id,)
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        return {}
    try:
        gravado = json.loads(row[0])
    except json.JSONDecodeError:
        return {}
    return gravado if isinstance(gravado, dict) else {}


def gravar(
    db_path: Path, channel_id: str, escolhas: dict[str, str], tabela: Tabela = "modelos_ia"
) -> None:
    """Grava (UPSERT) as escolhas do canal. Escrita idempotente."""
    conn = _conectar(db_path, tabela)
    try:
        conn.execute(
            f"INSERT INTO {tabela} (channel_id, escolhas_json) VALUES (?, ?) "
            "ON CONFLICT(channel_id) DO UPDATE SET escolhas_json = excluded.escolhas_json",
            (channel_id, json.dumps(escolhas, ensure_ascii=False)),
        )
        conn.commit()
    finally:
        conn.close()
