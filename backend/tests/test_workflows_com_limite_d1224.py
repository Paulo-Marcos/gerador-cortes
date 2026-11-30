"""Release e auditoria não ficam presos até o teto de 6 horas do GitHub (D-1224).

A D-1218 deu prazo a todos os jobs do `ci.yml`; estes dois workflows ficaram de
fora. Quase todo o tempo deles é conversa com a API do GitHub, sem limite próprio
no passo: o que travar ali, só o limite do job corta.
"""

from pathlib import Path

import pytest
import yaml

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"

PRAZO_DO_GITHUB_MIN = 360  # o que vale quando o job não declara a chave
MAIOR_PRAZO_ACEITO_MIN = 30
VEZES_A_MAIS_LENTA = 3
# Nos jobs de poucos segundos um múltiplo da medida não daria folga nenhuma:
# quem manda é o piso. O do release é o dobro porque a amostra dele é pequena.
MENOR_FOLGA_MIN = {"release.yml": 10, "auditoria.yml": 5}

# A execução mais lenta de cada job, medida em 29/11/2026 em todas as execuções
# verdes: 9 do release (04/07 a 06/11) e 522 da auditoria (30/09 a 29/11).
MAIS_LENTA_S = {
    ("release.yml", "release"): 14,
    ("auditoria.yml", "registrar"): 15,
}


def _jobs(workflow: str) -> dict:
    return yaml.safe_load((WORKFLOWS / workflow).read_text(encoding="utf-8"))["jobs"]


def _prazo_min(workflow: str, job: str) -> int:
    return _jobs(workflow)[job].get("timeout-minutes", PRAZO_DO_GITHUB_MIN)


@pytest.mark.parametrize("workflow", MENOR_FOLGA_MIN)
def test_todo_job_tem_prazo_proprio(workflow):
    """Vale também para job novo, sem ninguém mexer neste arquivo."""
    sem_prazo_curto = {
        job: _prazo_min(workflow, job)
        for job in _jobs(workflow)
        if not 0 < _prazo_min(workflow, job) <= MAIOR_PRAZO_ACEITO_MIN
    }

    assert not sem_prazo_curto, (
        f"dê `timeout-minutes` de até {MAIOR_PRAZO_ACEITO_MIN} em {workflow} a: {sem_prazo_curto}"
    )


@pytest.mark.parametrize(("workflow", "job"), MAIS_LENTA_S)
def test_prazo_tem_folga_sobre_a_execucao_mais_lenta(workflow, job):
    minimo_s = max(
        VEZES_A_MAIS_LENTA * MAIS_LENTA_S[workflow, job],
        MENOR_FOLGA_MIN[workflow] * 60,
    )

    assert _prazo_min(workflow, job) * 60 >= minimo_s, (
        "prazo curto cancela execução que só foi lenta"
    )
