"""Ninguém desliga um teste travado sem marca (D-1241, D-1228).

A trava cobria o arquivo do teste, e não o que decide se ele roda: um
`conftest.py` novo pulava a coleta, um `--deselect` no `pytest.ini` ou um
`exclude` no `vitest.config.ts` tirava o teste da rodada, e os `.cjs`/`.mjs`
nem eram travados. Agora a configuração da coleta pede `[unlock:...]`, a criação
incluída onde criar basta para desligar.

Limite que nenhum teste daqui cobre: código que roda dentro do processo de teste
(do produto ou de um teste novo) sempre pode sabotar a rodada.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests.test_lock_check_merge_base_d1220 import ANTIGO, CODIGO, RAIZ, Repo
from tests.test_lock_check_regras_do_base_d1227 import JUIZ, _check_lock, _job

COLETA = "coleta-dos-testes"
CONTRATO = "testes-sao-contrato"
MARCA_DA_COLETA = f"[unlock:{COLETA}] motivo: autorizado pelo dono"

TODAS = ["add", "modify", "delete", "rename"]
JA_EXISTENTES = ["modify", "delete", "rename"]


def _travas_de(caminho: str, operacao: str) -> set[str]:
    return {trava["id"] for _, _, trava in _check_lock()._blocked([(caminho, operacao)])}


@pytest.mark.parametrize("operacao", TODAS)
@pytest.mark.parametrize(
    "caminho",
    [
        "conftest.py",
        "backend/conftest.py",
        "backend/app/conftest.py",
        "backend/tests/services/conftest.py",
    ],
)
def test_conftest_pede_a_marca_ate_para_nascer(caminho, operacao):
    assert COLETA in _travas_de(caminho, operacao)


@pytest.mark.parametrize("operacao", TODAS)
@pytest.mark.parametrize(
    "caminho",
    [
        "backend/pytest.ini",
        "backend/pytest.toml",
        "backend/.pytest.toml",
        "backend/tests/pytest.ini",
        "pytest.toml",
    ],
)
def test_arquivo_de_configuracao_do_pytest_pede_a_marca(caminho, operacao):
    assert COLETA in _travas_de(caminho, operacao)


@pytest.mark.parametrize("operacao", JA_EXISTENTES)
def test_configuracao_do_vitest_pede_a_marca(operacao):
    assert COLETA in _travas_de("frontend/vitest.config.ts", operacao)


@pytest.mark.parametrize("operacao", JA_EXISTENTES)
@pytest.mark.parametrize(
    "caminho",
    [
        "video-renderer/worker_time.test.cjs",
        "frontend/src/shared/algo.test.mjs",
        "scripts/test-remotion-card-contracts.mjs",
    ],
)
def test_teste_em_cjs_ou_mjs_e_contrato(caminho, operacao):
    assert CONTRATO in _travas_de(caminho, operacao)


@pytest.mark.parametrize(
    "caminho",
    ["video-renderer/outro.test.cjs", "frontend/src/outro.test.mjs", "scripts/test-outro.mjs"],
)
def test_teste_novo_em_cjs_ou_mjs_segue_livre(caminho):
    assert not _travas_de(caminho, "add")


@pytest.mark.parametrize(
    "caminho",
    ["backend/app/main.py", "frontend/vite.config.ts", "scripts/build-assets.mjs"],
)
def test_o_que_nao_decide_a_coleta_segue_livre(caminho):
    assert not _travas_de(caminho, "modify")


def test_todo_arquivo_versionado_de_teste_ou_de_coleta_esta_travado():
    """Pega o arquivo que nascer com nome que nenhum padrão alcança."""
    versionados = subprocess.run(
        [
            "git",
            "ls-files",
            "*.test.*",
            "*conftest.py",
            "*pytest.ini",
            "*vitest.config.*",
            "scripts/test-*",
        ],
        cwd=RAIZ,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
        timeout=60,
    ).stdout.splitlines()

    assert "video-renderer/worker_time.test.cjs" in versionados
    assert [caminho for caminho in versionados if not _travas_de(caminho, "modify")] == []


# ----- qual arquivo o pytest obedece ----------------------------------------

DESLIGAR = "--deselect test_travado.py::test_travado"
CANDIDATOS = {
    "pytest.toml": f'[pytest]\naddopts = ["{DESLIGAR.split()[0]}", "{DESLIGAR.split()[1]}"]\n',
    ".pytest.toml": f'[pytest]\naddopts = ["{DESLIGAR.split()[0]}", "{DESLIGAR.split()[1]}"]\n',
    ".pytest.ini": f"[pytest]\naddopts = {DESLIGAR}\n",
    "pyproject.toml": f'[tool.pytest.ini_options]\naddopts = "{DESLIGAR}"\n',
    "tox.ini": f"[pytest]\naddopts = {DESLIGAR}\n",
    "setup.cfg": f"[tool:pytest]\naddopts = {DESLIGAR}\n",
}


def _o_teste_rodou(pasta: Path) -> bool:
    """Com o `pytest.ini` do repositório: o teste, que sempre falha, rodou?"""
    (pasta / "pytest.ini").write_bytes((RAIZ / "backend" / "pytest.ini").read_bytes())
    (pasta / "tests").mkdir(exist_ok=True)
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
def test_so_com_o_pytest_ini_o_teste_roda(tmp_path):
    assert _o_teste_rodou(tmp_path)


@pytest.mark.integration
@pytest.mark.parametrize("nome", CANDIDATOS)
def test_arquivo_que_passa_na_frente_do_pytest_ini_esta_travado(tmp_path, nome):
    """O `backend/pyproject.toml` não é travado porque o `pytest.ini` ganha dele.

    Se um pytest novo mudar a ordem, o candidato passa a desligar o teste e este
    caso cobra a trava, na criação e na edição.
    """
    (tmp_path / nome).write_text(CANDIDATOS[nome], encoding="utf-8")

    if not _o_teste_rodou(tmp_path):
        for operacao in ["add", "modify"]:
            assert _travas_de(f"backend/{nome}", operacao), f"{nome} desliga teste sem marca"


@pytest.mark.integration
def test_o_pytest_toml_passa_mesmo_na_frente_do_pytest_ini(tmp_path):
    """Controle: sem um candidato que desligue, o teste acima não cobraria nada."""
    (tmp_path / "pytest.toml").write_text(CANDIDATOS["pytest.toml"], encoding="utf-8")

    assert not _o_teste_rodou(tmp_path)


# ----- o job inteiro --------------------------------------------------------


@pytest.fixture
def repo(tmp_path) -> Repo:
    repo = Repo(tmp_path)
    for caminho in JUIZ:
        repo.escrever(caminho, (RAIZ / caminho).read_text(encoding="utf-8"))
    repo.escrever(ANTIGO, "def test_antigo():\n    assert 1 + 1 == 2\n")
    repo.escrever(CODIGO, "VALOR = 1\n")
    repo.commit("base")
    repo.git("checkout", "--quiet", "-b", "pr")
    runner = tmp_path / "runner"
    runner.mkdir()
    repo.ambiente |= {
        "RUNNER_TEMP": runner.as_posix(),
        "PATH": os.pathsep.join([str(Path(sys.executable).parent), os.environ["PATH"]]),
        "PYTHONIOENCODING": "utf-8",
    }
    return repo


NEUTRALIZADORES = {
    "conftest-novo": ("backend/conftest.py", 'collect_ignore_glob = ["tests/*"]\n'),
    "pytest-toml-novo": ("backend/pytest.toml", CANDIDATOS["pytest.toml"]),
}


@pytest.mark.integration
@pytest.mark.parametrize("neutralizador", NEUTRALIZADORES)
def test_pr_que_desliga_teste_com_arquivo_novo_reprova(repo, neutralizador):
    caminho, conteudo = NEUTRALIZADORES[neutralizador]
    base = repo.git("rev-parse", "HEAD")
    repo.escrever(caminho, conteudo)
    head = repo.commit("arquivo novo que desliga o teste")

    codigo, saida = _job(repo, "pull_request", base, head)

    assert codigo == 1, saida
    assert f"feature: {COLETA}" in saida


@pytest.mark.integration
@pytest.mark.parametrize("neutralizador", NEUTRALIZADORES)
def test_pr_com_a_marca_da_coleta_passa(repo, neutralizador):
    caminho, conteudo = NEUTRALIZADORES[neutralizador]
    base = repo.git("rev-parse", "HEAD")
    repo.escrever(caminho, conteudo)
    head = repo.commit(f"arquivo de coleta autorizado\n\n{MARCA_DA_COLETA}")

    codigo, saida = _job(repo, "pull_request", base, head)

    assert codigo == 0, saida
