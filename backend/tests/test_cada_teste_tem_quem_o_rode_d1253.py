"""Todo teste versionado roda no CI e é contrato (D-1253, D-1252).

Um teste travado que nenhum executor alcança é contrato só no papel: o
`AutoFitText.test.tsx` morava no video-renderer, sem executor de componente, e
o `worker_time.test.cjs` não era chamado por nenhum script. Os testes em
JavaScript puro rodam pelo `test:cards` do video-renderer, que o CI chama; o
valor do script fica cobrado aqui, porque trocá-lo desligaria os testes sem
tocar em nenhum deles.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import PurePosixPath

import pytest

from tests.test_lock_check_merge_base_d1220 import RAIZ
from tests.test_lock_check_regras_do_base_d1227 import _check_lock
from tests.test_travas_da_coleta_de_testes_d1241 import CONTRATO, JA_EXISTENTES, _travas_de

TEST_CARDS = "node ../scripts/test-remotion-card-contracts.mjs && node worker_time.test.cjs"


def _versionados(*padroes: str) -> list[str]:
    return subprocess.run(
        ["git", "ls-files", *padroes],
        cwd=RAIZ,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
        timeout=60,
    ).stdout.splitlines()


def _test_cards() -> str:
    pacote = json.loads((RAIZ / "video-renderer" / "package.json").read_text(encoding="utf-8"))
    return pacote["scripts"]["test:cards"]


def _rodados_pelo_test_cards() -> set[str]:
    """Os arquivos que o `node` do script recebe, a partir da raiz do repositório."""
    alvos = re.findall(r"\bnode\s+(\S+)", _test_cards())
    return {
        str(PurePosixPath("video-renderer", alvo)).replace("video-renderer/../", "")
        for alvo in alvos
    }


def test_test_cards_roda_os_testes_em_javascript_do_renderer():
    assert _test_cards() == TEST_CARDS


def test_todo_teste_versionado_tem_quem_o_rode():
    """O vitest do frontend coleta o que está sob `frontend/`; o resto, o `test:cards`."""
    sem_executor = [
        caminho
        for caminho in _versionados("*.test.*", "*.spec.*", "scripts/test-*")
        if not caminho.startswith("frontend/") and caminho not in _rodados_pelo_test_cards()
    ]

    assert "scripts/test-remotion-card-contracts.mjs" in _rodados_pelo_test_cards()
    assert sem_executor == []


def test_todo_arquivo_versionado_de_teste_ou_de_coleta_esta_travado():
    """A guarda da D-1241 com os nomes que ela não procurava."""
    versionados = _versionados(
        "*.test.*",
        "*.spec.*",
        "*conftest.py",
        "*pytest.ini",
        "*pytest.toml",
        "*vitest.config.*",
        "scripts/test-*",
    )

    travados = {
        caminho for caminho, _, _ in _check_lock()._blocked([(c, "modify") for c in versionados])
    }

    assert "video-renderer/worker_time.test.cjs" in versionados
    assert [caminho for caminho in versionados if caminho not in travados] == []


OUTROS_NOMES_DE_TESTE = [
    "frontend/src/algo.spec.ts",
    "frontend/src/algo.spec.tsx",
    "video-renderer/algo.spec.cjs",
    "frontend/src/algo.test.js",
    "frontend/src/algo.test.jsx",
    "frontend/src/algo.test.mts",
    "frontend/src/algo.test.cts",
]


@pytest.mark.parametrize("operacao", JA_EXISTENTES)
@pytest.mark.parametrize("caminho", OUTROS_NOMES_DE_TESTE)
def test_teste_em_spec_ou_em_outra_extensao_e_contrato(caminho, operacao):
    assert CONTRATO in _travas_de(caminho, operacao)


@pytest.mark.parametrize("caminho", OUTROS_NOMES_DE_TESTE)
def test_teste_novo_em_spec_ou_em_outra_extensao_segue_livre(caminho):
    assert not _travas_de(caminho, "add")
