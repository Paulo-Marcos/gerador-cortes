"""A deny list dos agentes vale no disco D como no C, sem soltar o C.

A PROD e o checkout de desenvolvimento moram em `D:\\PRD` e `D:\\DEV`, e as
travas só conheciam o C. O `test_permissoes_dos_agentes_d1156.py` cobra do C uma
trava para cada pasta e deixa os worktrees livres. Aqui se cobra que o D seja o
espelho exato do C: assim, tudo o que aquele teste garante vale nos dois.
"""

import json
from pathlib import Path

CONFIGURACAO = Path(__file__).resolve().parents[2] / ".claude" / "settings.json"


def _negadas() -> set[str]:
    return set(json.loads(CONFIGURACAO.read_text(encoding="utf-8"))["permissions"]["deny"])


def _do_disco(disco: str) -> set[str]:
    """As regras do disco, sem a letra dele: `Read(PRD/**)`."""
    raiz = f"(//{disco}/"
    return {regra.replace(raiz, "(") for regra in _negadas() if raiz in regra}


def test_a_prod_e_negada_nos_dois_discos():
    esperadas = {f"{acao}(//{disco}/PRD/**)" for acao in ("Read", "Edit") for disco in "cd"}

    assert esperadas <= _negadas()


def test_as_travas_do_disco_d_espelham_as_do_c():
    assert _do_disco("d") == _do_disco("c")
