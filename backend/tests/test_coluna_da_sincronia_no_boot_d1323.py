"""D-1323: o banco de antes da coluna `sincronia_da_live` a ganha no boot.

O teste da D-701 tira uma lista fixa de colunas, que é anterior a esta.
"""

import sqlite3

from tests.test_schema_no_boot_d701 import _banco_antigo, _boot


def test_live_de_antes_da_coluna_fica_como_nunca_medida(tmp_path, monkeypatch):
    db = tmp_path / "antigo.db"
    _banco_antigo(db)
    with sqlite3.connect(db) as c:
        c.execute("ALTER TABLE projetos DROP COLUMN sincronia_da_live")

    _boot(db, monkeypatch)

    with sqlite3.connect(db) as c:
        linhas = c.execute("SELECT id, sincronia_da_live FROM projetos").fetchall()
    assert linhas == [("p1", None)]
