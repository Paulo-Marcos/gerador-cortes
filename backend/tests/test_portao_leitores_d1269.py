"""Quem lê o repositório como dado roda sempre no portão enxuto, dos dois lados (D-1269).

A `opacidadeArbitraria` barrou a D-1244 no portão completo; o `vitest related` não a
escolheria, porque ela varre o `git ls-files` sem importar ninguém. O portão acha esses
testes pelo meio de ler, sem lista à mão. Os dois primeiros testes conferem a marca contra
o repositório de verdade, por um critério independente do dela (a chamada que lê, ou subir
da própria pasta). Leitura por caminho relativo à pasta corrente escapa dos dois.
"""

import importlib.util
import re
from pathlib import Path

import pytest

from tests.test_portao_delta_d1264 import (  # noqa: F401 — fixtures e apoio do teste irmão
    _mudar,
    _rodar,
    delta,
    portao,
    raiz_com_venv,
    repo,
)

RAIZ = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    "portao_leitores_d1269", RAIZ / "bin" / "portao_leitores.py"
)
leitores = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(leitores)


# --- o repositório de verdade --------------------------------------------------------


def test_todo_teste_do_frontend_que_chama_o_disco_ou_o_git_e_leitor():
    chamada = re.compile(r"\b(?:readFile|readFileSync|readdirSync|readdir|execFileSync|execSync)\(")
    fontes = (RAIZ / "frontend" / "src").rglob("*.ts*")
    que_chamam = {
        f.relative_to(RAIZ).as_posix() for f in fontes if chamada.search(f.read_text("utf-8"))
    }
    achados = set(leitores.leitores_do_frontend(RAIZ))

    assert que_chamam - achados == set()
    qualidade = "frontend/src/shared/qualidade/__tests__"
    assert {f"{qualidade}/opacidadeArbitraria.test.ts", f"{qualidade}/catraca.ts"} <= achados


def test_todo_teste_do_backend_que_sobe_da_propria_pasta_e_leitor():
    sobe = re.compile(r"\.resolve\(\)\.parent")
    testes = (RAIZ / "backend" / "tests").rglob("*.py")
    que_sobem = {
        f.relative_to(RAIZ).as_posix() for f in testes if sobe.search(f.read_text("utf-8"))
    }
    achados = set(leitores.leitores_do_backend(RAIZ))

    assert len(que_sobem) > 50, "o critério tem de enxergar os testes que sobem"
    assert que_sobem - achados == set()
    assert "backend/tests/domain/test_palco_componentes_d911.py" in achados


# --- a marca ------------------------------------------------------------------------


@pytest.mark.parametrize(
    "texto",
    [
        "import { readFileSync } from 'node:fs';",
        'import fs from "fs";',
        "import { execFileSync } from 'child_process';",
        "const m = import.meta.glob('../**/*.tsx', { eager: true });",
        "import fonte from '../Tela.tsx?raw';",
        "import { createRequire } from 'module';",
    ],
)
def test_marca_do_frontend(tmp_path, texto):
    arquivo = tmp_path / "frontend" / "src" / "a" / "x.test.ts"
    arquivo.parent.mkdir(parents=True)
    arquivo.write_text(texto, encoding="utf-8")

    assert leitores.leitores_do_frontend(tmp_path) == ["frontend/src/a/x.test.ts"]


@pytest.mark.parametrize(
    "texto",
    [
        "RAIZ = Path(__file__).resolve().parents[3]",
        "fonte = Path(modulo.__file__).read_text()",
        "cwd = servico._REPO_ROOT",
        "assert 'x' in inspect.getsource(servico)",
        "pasta = Path.cwd()",
    ],
)
def test_marca_do_backend(tmp_path, texto):
    arquivo = tmp_path / "backend" / "tests" / "services" / "test_x.py"
    arquivo.parent.mkdir(parents=True)
    arquivo.write_text(texto, encoding="utf-8")

    assert leitores.leitores_do_backend(tmp_path) == ["backend/tests/services/test_x.py"]


def test_quem_nao_le_o_repositorio_fica_de_fora(tmp_path):
    for caminho, texto in {
        "frontend/src/a.test.tsx": "import { render } from '@testing-library/react';\n",
        "backend/tests/domain/test_a.py": "from app.domain import a\n",
    }.items():
        (tmp_path / caminho).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / caminho).write_text(texto, encoding="utf-8")

    assert leitores.leitores_do_frontend(tmp_path) == []
    assert leitores.leitores_do_backend(tmp_path) == []


# --- o que o portão roda ------------------------------------------------------------

VARREDURA = "src/shared/ui/__tests__/opacidadeArbitraria.test.ts"


@pytest.fixture
def com_leitores(raiz_com_venv):  # noqa: F811
    """Uma varredura em cada lado, que não importa nem cita arquivo nenhum do app."""
    raiz_com_venv.escrever(
        f"frontend/{VARREDURA}", "import { execFileSync } from 'node:child_process'\n"
    )
    raiz_com_venv.escrever(
        "backend/tests/domain/test_varre.py", "APP = Path(__file__).parents[2].rglob('*.py')\n"
    )
    raiz_com_venv.escrever("backend/tests/apoio_que_le.py", "APP = Path(__file__).parents[1]\n")
    raiz_com_venv.escrever(
        "backend/tests/domain/test_usa_apoio_que_le.py", "from tests.apoio_que_le import APP\n"
    )
    raiz_com_venv.escrever("backend/tests/domain/__init__.py", "")
    raiz_com_venv.passou(raiz_com_venv.commit("leitores"))
    return raiz_com_venv


def _chamada(comandos, *inicio: str) -> list[str]:
    return next(c for _, c in comandos if c[: len(inicio)] == list(inicio))


@pytest.mark.parametrize(
    "caminho",
    ["backend/app/domain/regra.py", "frontend/src/features/Tela.tsx", "docs/adr.md"],
)
def test_varreduras_dos_dois_lados_rodam_em_qualquer_delta(
    com_leitores, monkeypatch, capsys, caminho
):
    _mudar(com_leitores, caminho, "LIMITE = 2\n")

    codigo, comandos, saida = _rodar(com_leitores, monkeypatch, capsys)

    assert codigo == 0
    assert "Portão DELTA" in saida
    assert VARREDURA in _chamada(comandos, "npx", "vitest", "related", "--run")
    chamada_do_pytest = _chamada(comandos, "python", "-m", "pytest")
    assert "tests/domain/test_varre.py" in chamada_do_pytest
    assert "tests/domain/test_usa_apoio_que_le.py" in chamada_do_pytest, "o apoio lê por ele"
    assert "tests/services/test_solto.py" not in chamada_do_pytest


def test_delta_so_do_backend_nao_paga_lint_nem_tipos_do_frontend(com_leitores, monkeypatch, capsys):
    _mudar(com_leitores, "backend/app/domain/regra.py", "LIMITE = 2\n")

    _, comandos, _ = _rodar(com_leitores, monkeypatch, capsys)

    do_frontend = [c[1:3] for pasta, c in comandos if pasta == "frontend"]
    assert do_frontend == [["vitest", "related"]]


# --- a linha de comando do npx ------------------------------------------------------


def test_lotes_cabem_no_limite_e_nao_perdem_arquivo():
    arquivos = [f"src/pasta/arquivo{i:03}.test.ts" for i in range(100)]

    lotes = portao.em_lotes(arquivos, 1000)

    assert len(lotes) == 3, "cada lote enche antes de abrir o próximo"
    assert [a for lote in lotes for a in lote] == arquivos
    assert all(len(" ".join(lote)) <= 1000 for lote in lotes)


def test_um_arquivo_maior_que_o_limite_ainda_roda():
    assert portao.em_lotes(["x" * 50, "y"], 10) == [["x" * 50], ["y"]]


def test_muitos_leitores_rodam_em_mais_de_um_vitest(com_leitores, monkeypatch, capsys):
    """O npx é um .cmd: acima de 8191 caracteres o cmd.exe recusa a linha inteira."""
    nomes = [f"src/{'p' * 60}/leitor{i:03}.test.ts" for i in range(150)]
    for nome in nomes:
        com_leitores.escrever(f"frontend/{nome}", "import fs from 'node:fs'\n")
    com_leitores.passou(com_leitores.commit("muitos"))
    _mudar(com_leitores, "backend/app/domain/regra.py", "LIMITE = 2\n")

    codigo, comandos, _ = _rodar(com_leitores, monkeypatch, capsys)

    assert codigo == 0
    vitests = [c for _, c in comandos if c[:3] == ["npx", "vitest", "related"]]
    assert len(vitests) > 1
    assert all(len(" ".join(c)) < 8000 for c in vitests)
    assert set(nomes) <= {a for c in vitests for a in c}
