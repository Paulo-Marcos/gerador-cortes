"""Nenhum job do CI fica preso até o teto de 6 horas do GitHub (D-1218).

A D-1207 limitou só o job do Windows, o que travou. Os outros seguiam sem
`timeout-minutes`: o pytest do backend já herda o limite por teste do
`backend/pytest.ini`, mas o que trava fora de um teste, no vitest ou no render,
só o limite do job corta.

O "CI ok" também tem prazo, e ele não conta a espera pelos outros jobs: o
`needs` segura o job antes de ele começar, e o relógio do GitHub só anda com o
job rodando. Medido nas mesmas 100 execuções: em nenhuma o "CI ok" começou antes
de o último dos outros terminar, e ele nunca passou de 5 s.
"""

import configparser
from pathlib import Path

import pytest
import yaml

RAIZ = Path(__file__).resolve().parents[2]
CI = RAIZ / ".github" / "workflows" / "ci.yml"
PYTEST_INI = RAIZ / "backend" / "pytest.ini"

PRAZO_DO_GITHUB_MIN = 360  # o que vale quando o job não declara a chave
MAIOR_PRAZO_ACEITO_MIN = 30
# Instalar dependências e baixar actions varia mais que o trabalho em si; nos
# jobs de poucos segundos, só um múltiplo da medida daria folga nenhuma.
MENOR_FOLGA_MIN = 5
VEZES_A_MAIS_LENTA = 3

# Medido em 29/11/2026 nas 100 execuções verdes mais recentes (22 a 29/11): a
# execução mais lenta de cada job. O do Windows é cobrado pela D-1207.
MAIS_LENTA_S = {
    "secret-scan": 16,
    "backend": 227,
    "frontend": 216,
    "video-renderer": 268,
    "ci-ok": 5,
}


def _jobs() -> dict:
    return yaml.safe_load(CI.read_text(encoding="utf-8"))["jobs"]


def _prazo_min(job: str) -> int:
    return _jobs()[job].get("timeout-minutes", PRAZO_DO_GITHUB_MIN)


def test_todo_job_tem_prazo_proprio():
    """Vale também para job novo, sem ninguém mexer neste arquivo."""
    sem_prazo_curto = {
        job: _prazo_min(job) for job in _jobs() if not 0 < _prazo_min(job) <= MAIOR_PRAZO_ACEITO_MIN
    }

    assert not sem_prazo_curto, (
        f"dê `timeout-minutes` de até {MAIOR_PRAZO_ACEITO_MIN} a: {sem_prazo_curto}"
    )


@pytest.mark.parametrize("job", MAIS_LENTA_S)
def test_prazo_tem_folga_sobre_a_execucao_mais_lenta(job):
    minimo_s = max(VEZES_A_MAIS_LENTA * MAIS_LENTA_S[job], MENOR_FOLGA_MIN * 60)

    assert _prazo_min(job) * 60 >= minimo_s, "prazo curto cancela execução que só foi lenta"


def test_no_backend_o_limite_por_teste_dispara_antes_do_prazo_do_job():
    leitor = configparser.ConfigParser(interpolation=None)
    leitor.read(PYTEST_INI, encoding="utf-8")
    limite_por_teste_s = leitor["pytest"].getfloat("faulthandler_timeout")

    assert limite_por_teste_s + MAIS_LENTA_S["backend"] < _prazo_min("backend") * 60, (
        "o job seria cancelado antes de o alarme do teste nomear o culpado"
    )
