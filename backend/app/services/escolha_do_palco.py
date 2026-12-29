"""O que um projeto ou um corte escolheu do palco, por tipo de vídeo: onde fica guardado.

Só a leitura e a escrita do registro (`escopo:<escopo>:<id>`, na tabela dos
componentes do canal). A cascata que o usa está em `palco_por_escopo` (D-923).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.core import channel_paths
from app.domain.canal import palco_do_escopo
from app.infrastructure import palco_componentes_store


def _chave(escopo: str, alvo_id: str) -> str:
    return f"escopo:{escopo}:{alvo_id}"


def _db(db_path: Path | None) -> Path:
    return db_path if db_path is not None else channel_paths.settings_db_path()


def _ler_registro(escopo: str, alvo_id: str | None, db_path: Path | None) -> dict[str, dict]:
    banco = _db(db_path)
    if not alvo_id or not banco.exists():
        return {}
    return palco_do_escopo.normalizar(
        palco_componentes_store.ler_palco_componentes(banco, _chave(escopo, alvo_id))
    )


def ler(
    escopo: str, alvo_id: str | None, tipo: str, *, db_path: Path | None = None
) -> dict[str, Any]:
    """O que o projeto ou o corte escolheu para o tipo (vazio = herda)."""
    return _ler_registro(escopo, alvo_id, db_path).get(tipo, {})


def gravar(
    escopo: str, alvo_id: str, tipo: str, escolha: dict[str, Any], *, db_path: Path | None = None
) -> None:
    """Troca a escolha do tipo; vazia, o escopo volta a herdar. O outro tipo não muda."""
    registro = _ler_registro(escopo, alvo_id, db_path)
    if not escolha and tipo not in registro:
        return
    registro[tipo] = escolha
    palco_componentes_store.gravar_palco_componentes(
        _db(db_path), _chave(escopo, alvo_id), palco_do_escopo.normalizar(registro)
    )
