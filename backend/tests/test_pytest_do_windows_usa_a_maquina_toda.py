"""O pytest do job Windows usa a máquina toda e grava no disco do checkout.

Medido em 26/12/2026: o passo levava de 17 a 27 min, com o job limitado a 30. O
`-n auto` conta núcleos físicos e abria só 2 processos, e os testes que gravam
banco em arquivo eram quase metade do tempo.
"""

from pathlib import Path

import yaml

CI = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "ci.yml"


def _env_do_pytest(job: str) -> dict:
    passos = yaml.safe_load(CI.read_text(encoding="utf-8"))["jobs"][job]["steps"]
    return next(p for p in passos if p.get("name") == "Run pytest").get("env", {})


def test_o_windows_abre_quatro_processos():
    assert _env_do_pytest("windows")["PYTEST_XDIST_AUTO_NUM_WORKERS"] == "4"


def test_o_temporario_do_windows_fica_no_disco_do_checkout():
    env = _env_do_pytest("windows")
    assert env["TEMP"] == env["TMP"] == "${{ runner.temp }}"
