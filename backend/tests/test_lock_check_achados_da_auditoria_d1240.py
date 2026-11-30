"""Dois furos que a security-audit do PR da D-1240 achou.

1. No Windows o disco não olha a caixa: o pytest lê um `Pytest.toml` como o
   `pytest.toml` e o põe na frente do `pytest.ini`, mas o nome passava livre
   pela trava, que comparava a caixa exata.
2. O passo "Run commit message check" também escreve o assunto do commit no log,
   e ficou fora do `::stop-commands::` (D-1229).
"""

from __future__ import annotations

import sys

import pytest

from tests.test_lock_check_fecha_na_duvida_d1240 import _o_que_o_runner_executaria
from tests.test_lock_check_merge_base_d1220 import CODIGO, RAIZ, Repo
from tests.test_lock_check_regras_do_base_d1227 import _check_lock, _rodar
from tests.test_travas_da_coleta_de_testes_d1241 import CANDIDATOS, _o_teste_rodou

PASSO = "Run commit message check"
CONFERENTE = "bin/check_commit_msg.py"


def _travas_de(caminho: str, operacao: str) -> set[str]:
    return {trava["id"] for _, _, trava in _check_lock()._blocked([(caminho, operacao)])}


@pytest.mark.parametrize("operacao", ["add", "modify", "delete", "rename"])
@pytest.mark.parametrize(
    "caminho",
    [
        "backend/Pytest.toml",
        "backend/.PYTEST.toml",
        "backend/PyTest.INI",
        "backend/tests/CONFTEST.py",
    ],
)
def test_a_trava_nao_se_dribla_trocando_a_caixa_do_nome(caminho, operacao):
    assert "coleta-dos-testes" in _travas_de(caminho, operacao)


def test_a_lista_de_ignorados_continua_exata():
    """Ignorar sem olhar a caixa soltaria caminho que ninguém isentou."""
    modulo = _check_lock()

    assert modulo._is_ignored_path("backend/app/models.py")
    assert not modulo._is_ignored_path("backend/app/Models.py")


@pytest.mark.integration
@pytest.mark.skipif(sys.platform != "win32", reason="só o disco que ignora a caixa o lê")
def test_no_windows_o_pytest_obedece_ao_pytest_toml_com_outra_caixa(tmp_path):
    """A razão da trava: sem isto ela protegeria contra um arquivo inócuo."""
    (tmp_path / "Pytest.toml").write_text(CANDIDATOS["pytest.toml"], encoding="utf-8")

    assert not _o_teste_rodou(tmp_path)


@pytest.fixture
def repo(tmp_path) -> Repo:
    repo = Repo(tmp_path)
    repo.escrever(CONFERENTE, (RAIZ / CONFERENTE).read_text(encoding="utf-8"))
    repo.escrever(CODIGO, "VALOR = 1\n")
    repo.commit("🧹 chore(D-1): base")
    return repo


@pytest.mark.integration
@pytest.mark.parametrize("reprova", [True, False], ids=["reprova", "aprova"])
def test_assunto_no_log_do_conferente_nao_vira_comando(repo, reprova):
    """O formato antigo `##[` vale no meio da linha que o conferente imprime."""
    base = repo.git("rev-parse", "HEAD")
    repo.escrever(CODIGO, "VALOR = 2\n")
    forjado = "sem padrao ##[add-mask]forjado"
    head = repo.commit(forjado if reprova else "🧹 chore(D-2): muda o valor")
    repo.ambiente |= {"PYTHONIOENCODING": "utf-8"}

    codigo, saida = _rodar(
        repo,
        PASSO,
        {"steps.range.outputs.base": base, "steps.range.outputs.head": head},
    )
    executados, senhas, sem_retomada = _o_que_o_runner_executaria(saida)

    assert codigo == (1 if reprova else 0), saida
    assert (forjado in saida) is reprova
    assert executados == []
    assert sem_retomada is None
    assert len(senhas) == 1
