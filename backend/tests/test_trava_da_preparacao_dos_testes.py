"""A preparação que o Vitest roda antes de todos os testes também pede a marca.

O `vitest.config.ts` já era travado, mas não o arquivo que ele carrega em
`setupFiles`: um `beforeEach((c) => c.skip())` ali pula a suíte inteira do
frontend com saída 0.
"""

from __future__ import annotations

import re

import pytest

from tests.test_lock_check_merge_base_d1220 import RAIZ
from tests.test_travas_da_coleta_de_testes_d1241 import COLETA, TODAS, _travas_de


@pytest.mark.parametrize("operacao", TODAS)
def test_a_preparacao_dos_testes_do_frontend_pede_a_marca(operacao):
    assert COLETA in _travas_de("frontend/vitest.setup.ts", operacao)


def test_toda_preparacao_que_o_vitest_carrega_esta_travada():
    """Uma segunda preparação, com outro nome, não pode nascer fora da trava."""
    config = (RAIZ / "frontend" / "vitest.config.ts").read_text(encoding="utf-8")
    trechos = re.findall(r"(?:setupFiles|globalSetup)\s*:\s*(\[[^\]]*\]|['\"][^'\"]+['\"])", config)
    arquivos = re.findall(r"['\"](?:\./)?([^'\"]+)['\"]", " ".join(trechos))

    soltos = [a for a in arquivos if COLETA not in _travas_de(f"frontend/{a}", "modify")]

    assert len(trechos) == len(re.findall(r"\b(?:setupFiles|globalSetup)\b", config))
    assert soltos == []
