"""A suíte de ponta a ponta barra o merge: afrouxar um caso dela pede autorização do dono.

Trava também o canal inventado e as sondas: tirar um dado ou uma medida deixa o caso
verde sem conferir nada. Lê o `registry.yaml` de verdade pelo próprio `bin/check-lock.py`.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

_RAIZ = Path(__file__).resolve().parents[2]
_ARQUIVOS = sorted(p.name for p in (_RAIZ / "backend" / "e2e").glob("*.py"))


def _travado(caminho: str, operacao: str) -> bool:
    spec = importlib.util.spec_from_file_location("check_lock", _RAIZ / "bin" / "check-lock.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return bool(modulo._blocked([(caminho, operacao)]))


def test_a_suite_tem_os_casos_os_dados_e_as_sondas():
    assert {"test_telas.py", "dados.py", "sondas.py"} <= set(_ARQUIVOS)


@pytest.mark.parametrize("operacao", ["modify", "delete", "rename"])
@pytest.mark.parametrize("arquivo", _ARQUIVOS)
def test_codigo_da_suite_fica_travado(arquivo, operacao):
    assert _travado(f"backend/e2e/{arquivo}", operacao)


def test_caso_novo_em_arquivo_novo_e_livre():
    assert not _travado("backend/e2e/test_novo.py", "add")


def test_o_readme_da_suite_fica_livre():
    assert not _travado("backend/e2e/README.md", "modify")
