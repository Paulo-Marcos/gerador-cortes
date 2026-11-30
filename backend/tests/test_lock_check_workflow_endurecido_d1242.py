"""O workflow do Lock Check: prazo, dependência, token e quem pode mexer nele.

- D-1225: sem `timeout-minutes`, um job preso dura até 6 h, o teto do GitHub;
- D-1242: o PyYAML instalado sem versão e o token do checkout gravado no
  `.git/config`, ao alcance do passo que roda código do PR;
- D-1242: workflow novo ou editado pede `[unlock:fluxos-do-github]`, julgado
  pelas regras do base.

Limite: o próprio `lock-check.yml` que roda é o do PR. A trava pega o workflow
novo e a edição dos outros, não quem reescreve o juiz do juiz.
"""

from __future__ import annotations

import re

import pytest
import yaml

from tests.test_lock_check_merge_base_d1220 import RAIZ, WORKFLOW
from tests.test_lock_check_regras_do_base_d1227 import _check_lock

FLUXOS = "fluxos-do-github"
JOB = "check-locks"

# D-1225, medido em 29/11/2026 nas 1506 execuções verdes (04/07 a 29/11):
# mediana 9 s, p99 22 s, mais lenta 210 s, 202 s deles no checkout.
MAIS_LENTA_S = 210
VEZES_A_MAIS_LENTA = 3
MAIOR_PRAZO_ACEITO_MIN = 30


def _workflow() -> dict:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _passos() -> list[dict]:
    return [passo for job in _workflow()["jobs"].values() for passo in job["steps"]]


def test_todo_job_do_lock_check_tem_prazo_proprio():
    sem_prazo = {
        nome: job.get("timeout-minutes")
        for nome, job in _workflow()["jobs"].items()
        if not 0 < job.get("timeout-minutes", 0) <= MAIOR_PRAZO_ACEITO_MIN
    }

    assert not sem_prazo


def test_prazo_tem_folga_sobre_a_execucao_mais_lenta():
    prazo_s = _workflow()["jobs"][JOB]["timeout-minutes"] * 60

    assert prazo_s >= VEZES_A_MAIS_LENTA * MAIS_LENTA_S


def test_todo_pip_install_do_job_tem_versao_exata():
    instalacoes = [
        linha.split("pip install", 1)[1].split()
        for passo in _passos()
        for linha in passo.get("run", "").splitlines()
        if "pip install" in linha
    ]

    assert instalacoes
    for pacotes in instalacoes:
        assert pacotes and all(re.fullmatch(r"[A-Za-z0-9_.-]+==[0-9][0-9.]*", p) for p in pacotes)


def test_checkout_nao_deixa_o_token_no_repositorio():
    """O passo do commit-message roda código do PR dentro do checkout."""
    checkouts = [p for p in _passos() if p.get("uses", "").startswith("actions/checkout@")]

    assert checkouts
    for passo in checkouts:
        assert passo["with"]["persist-credentials"] is False


def test_o_job_continua_so_lendo_e_sem_segredo_nem_action_de_terceiro():
    workflow = _workflow()

    assert workflow["permissions"] == {"contents": "read"}
    assert all("permissions" not in job for job in workflow["jobs"].values())
    assert "secrets." not in WORKFLOW.read_text(encoding="utf-8")
    for passo in _passos():
        if "uses" in passo:
            assert re.fullmatch(r"actions/[a-z-]+@[0-9a-f]{40}", passo["uses"]), passo["uses"]


# ----- a trava dos workflows ------------------------------------------------


def _travas_de(caminho: str, operacao: str) -> set[str]:
    return {trava["id"] for _, _, trava in _check_lock()._blocked([(caminho, operacao)])}


@pytest.mark.parametrize("operacao", ["add", "modify", "delete", "rename"])
@pytest.mark.parametrize(
    "caminho",
    [
        ".github/workflows/lock-check.yml",
        ".github/workflows/ci.yml",
        ".github/workflows/job-de-mesmo-nome.yml",
    ],
)
def test_workflow_novo_ou_editado_pede_a_marca(caminho, operacao):
    assert FLUXOS in _travas_de(caminho, operacao)


@pytest.mark.parametrize("caminho", [".github/dependabot.yml", ".github/pull_request_template.md"])
def test_o_que_o_actions_nao_executa_segue_livre(caminho):
    assert not _travas_de(caminho, "modify")


def test_a_documentacao_diz_o_que_a_trava_do_github_nao_fecha():
    """D-1240: quem lê a seção precisa saber que `.github/` não tem trava técnica."""
    texto = (RAIZ / "docs" / "processo-de-trabalho.md").read_text(encoding="utf-8")
    limites = texto.split("**O que isto não fecha.**", 1)[1].split("\n---", 1)[0]

    assert "`.github/` não tem trava técnica" in limites
    assert FLUXOS in limites
