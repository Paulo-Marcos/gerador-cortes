"""A coleta do pytest só se configura nos arquivos travados (D-1253).

A trava `coleta-dos-testes` pede a marca para criar ou mudar um `conftest.py`.
Um gancho do pytest declarado em outro arquivo teria o mesmo poder sem nome
travado, então ele só pode morar no `conftest.py`. O teste lê a declaração;
código que roda dentro do processo de teste segue no limite escrito em
`docs/processo-de-trabalho.md`.
"""

from __future__ import annotations

import ast
import os
import subprocess
import sys
from pathlib import Path
from textwrap import indent
from unicodedata import normalize

import pytest

from tests.test_lock_check_merge_base_d1220 import RAIZ
from tests.test_travas_da_coleta_de_testes_d1241 import DESLIGAR, _o_teste_rodou, _travas_de


def _nome_vinculado(no: ast.AST) -> str | None:
    """O nome que o nó deixa no módulo, em qualquer forma estática de vincular."""
    if isinstance(no, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
        return no.name
    if isinstance(no, ast.Name | ast.Attribute) and isinstance(no.ctx, ast.Store):
        return no.id if isinstance(no, ast.Name) else no.attr
    if isinstance(no, ast.MatchAs | ast.MatchStar):
        return no.name
    if isinstance(no, ast.alias) and (no.asname or no.name) == "pytest_plugins":
        return "pytest_plugins"
    return None


def _ganchos_fora_do_conftest(caminho: str, fonte: str) -> list[str]:
    # O filtro só poupa o parse. O Python normaliza o identificador (NFKC): o
    # filtro tem de ver o mesmo nome que o pytest vai ver.
    if Path(caminho).name == "conftest.py" or "pytest_" not in normalize("NFKC", fonte):
        return []
    return [
        f"{caminho}:{getattr(no, 'lineno', '?')} {nome}"
        for no in ast.walk(ast.parse(fonte, filename=caminho))
        if (nome := _nome_vinculado(no)) and nome.startswith("pytest_")
    ]


GANCHO = "def pytest_collection_modifyitems(config, items):\n    items.clear()\n"
FORA_DO_LUGAR = {
    "lista-de-plugins": ("backend/tests/test_novo.py", 'pytest_plugins = ["ajuda"]\n'),
    "lista-anotada": ("backend/tests/test_novo.py", 'pytest_plugins: list = ["ajuda"]\n'),
    "lista-somada": ("backend/tests/test_novo.py", 'pytest_plugins += ["ajuda"]\n'),
    "gancho-num-modulo": ("backend/tests/ajuda.py", GANCHO),
    "gancho-numa-classe": ("backend/app/ajuda.py", "class Ajuda:\n" + indent(GANCHO, "    ")),
    "gancho-assincrono": (
        "backend/tests/ajuda.py",
        "async def pytest_configure(config):\n    pass\n",
    ),
    "conftest-com-outra-caixa": ("backend/tests/Conftest.py", GANCHO),
    # O Python lê "\uff50" (p largo) como "p": o pytest vê `pytest_plugins`.
    "nome-com-letra-larga": ("backend/tests/test_novo.py", '\uff50ytest_plugins = ["ajuda"]\n'),
    # O pytest l\u00ea o atributo do m\u00f3dulo: vale qualquer forma de vincular o nome.
    "desempacotada": ("backend/tests/test_novo.py", 'pytest_plugins, _x = ["ajuda"], 0\n'),
    "importada": ("backend/tests/test_novo.py", "from ajuda import pytest_plugins\n"),
    "importada-com-apelido": (
        "backend/tests/test_novo.py",
        "from ajuda import x as pytest_plugins\n",
    ),
    "morsa": ("backend/tests/test_novo.py", '(pytest_plugins := ["ajuda"])\n'),
    "alvo-de-for": ("backend/tests/test_novo.py", 'for pytest_plugins in [["ajuda"]]:\n    pass\n'),
    "alvo-de-with": ("backend/tests/test_novo.py", "with abrir() as pytest_plugins:\n    pass\n"),
    "atributo": ("backend/tests/test_novo.py", 'modulo.pytest_plugins = ["ajuda"]\n'),
    "captura-de-match": (
        "backend/tests/test_novo.py",
        "match x:\n    case pytest_plugins:\n        pass\n",
    ),
    "gancho-por-lambda": ("backend/tests/ajuda.py", "pytest_configure = lambda config: None\n"),
}


@pytest.mark.parametrize("caso", FORA_DO_LUGAR)
def test_gancho_da_coleta_fora_do_conftest_reprova(caso):
    caminho, fonte = FORA_DO_LUGAR[caso]

    assert _ganchos_fora_do_conftest(caminho, fonte)


@pytest.mark.parametrize(
    "caminho, fonte",
    [
        ("backend/tests/conftest.py", GANCHO),
        ("backend/tests/conftest.py", 'pytest_plugins = ["ajuda"]\n'),
        ("backend/tests/test_novo.py", "def test_pytest_plugins():\n    plugins = []\n"),
        ("backend/tests/test_novo.py", "print(pytest_plugins_doc)\n"),
        ("backend/tests/test_novo.py", "import pytest_asyncio\n"),
        (
            "backend/tests/test_novo.py",
            "import pytest\n\n\n@pytest.fixture\ndef dado():\n    return 1\n",
        ),
    ],
)
def test_o_que_nao_configura_a_coleta_passa(caminho, fonte):
    assert _ganchos_fora_do_conftest(caminho, fonte) == []


def test_o_conftest_do_repositorio_passa():
    caminho = "backend/tests/conftest.py"

    assert _ganchos_fora_do_conftest(caminho, (RAIZ / caminho).read_text(encoding="utf-8")) == []


@pytest.mark.integration
def test_nenhum_arquivo_versionado_configura_a_coleta_fora_do_conftest():
    versionados = subprocess.run(
        ["git", "ls-files", "*.py"],
        cwd=RAIZ,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
        timeout=60,
    ).stdout.splitlines()

    achados = [
        achado
        for caminho in versionados
        for achado in _ganchos_fora_do_conftest(
            caminho, (RAIZ / caminho).read_text(encoding="utf-8-sig")
        )
    ]

    assert len(versionados) > 100
    assert achados == []


# ----- a tabela nativa do pytest 9 no pyproject (D-1252) ---------------------

PYPROJECT_NATIVO = '[tool.pytest]\naddopts = ["{}", "{}"]\n'.format(*DESLIGAR.split())


def _o_teste_rodou_sem_o_pytest_ini(pasta: Path) -> bool:
    (pasta / "test_travado.py").write_text(
        "def test_travado():\n    assert False\n", encoding="utf-8"
    )
    resultado = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "test_travado.py"],
        cwd=pasta,
        env={k: v for k, v in os.environ.items() if not k.startswith("PYTEST")},
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    assert resultado.returncode in (1, 5), resultado.stdout + resultado.stderr
    return resultado.returncode == 1


@pytest.mark.integration
def test_a_tabela_nativa_do_pyproject_perde_para_o_pytest_ini(tmp_path):
    (tmp_path / "pyproject.toml").write_text(PYPROJECT_NATIVO, encoding="utf-8")

    if not _o_teste_rodou(tmp_path):
        for operacao in ["add", "modify"]:
            assert _travas_de("backend/pyproject.toml", operacao), "pyproject desliga teste"


@pytest.mark.integration
def test_sem_o_pytest_ini_a_tabela_nativa_desligaria_o_teste(tmp_path):
    """Controle: o candidato acima desliga mesmo, quando nada passa na frente."""
    (tmp_path / "pyproject.toml").write_text(PYPROJECT_NATIVO, encoding="utf-8")

    assert not _o_teste_rodou_sem_o_pytest_ini(tmp_path)
