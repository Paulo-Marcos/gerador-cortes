"""Os presets padrão de cada canal, no `settings.db`: o gancho (D-901) e o palco (RN-81).

Uma tabela pequena para cada um, ao lado das de `settings_store`, no mesmo banco — o mesmo
arranjo do `capa_chatgpt_store`, e pelo mesmo motivo: o `settings_store` já
está no teto da catraca de tamanho (D-771), e o assunto é outro.

Guarda só o id do preset; o preset mora no banco do canal (`layout_presets`).
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Literal

_ESPERA_PELO_BANCO_MS = 30_000

Padrao = Literal["gancho", "palco"]


def _tabela(do: Padrao) -> str:
    return "palco_padrao_do_canal" if do == "palco" else "gancho_padrao_do_canal"


def _conectar(db_path: Path, tabela: str) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(f"PRAGMA busy_timeout={_ESPERA_PELO_BANCO_MS}")
    conn.execute(
        f"CREATE TABLE IF NOT EXISTS {tabela} "
        "(channel_id TEXT PRIMARY KEY, preset_id TEXT NOT NULL DEFAULT '')"
    )
    return conn


def ler(db_path: Path, channel_id: str, *, do: Padrao = "gancho") -> str:
    """O id do preset padrão do canal, ou "" quando não há."""
    tabela = _tabela(do)
    conn = _conectar(db_path, tabela)
    try:
        row = conn.execute(
            f"SELECT preset_id FROM {tabela} WHERE channel_id = ?", (channel_id,)
        ).fetchone()
    finally:
        conn.close()
    return row["preset_id"] if row is not None else ""


def gravar(db_path: Path, channel_id: str, preset_id: str, *, do: Padrao = "gancho") -> None:
    """Grava (UPSERT) o preset padrão do canal; "" tira o padrão."""
    tabela = _tabela(do)
    conn = _conectar(db_path, tabela)
    try:
        conn.execute(
            f"INSERT INTO {tabela} (channel_id, preset_id) VALUES (?, ?) "
            "ON CONFLICT(channel_id) DO UPDATE SET preset_id = excluded.preset_id",
            (channel_id, preset_id),
        )
        conn.commit()
    finally:
        conn.close()
