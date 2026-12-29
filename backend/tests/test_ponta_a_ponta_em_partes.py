"""O CI roda a suíte de ponta a ponta em partes, cada uma numa máquina.

Dividir abre um buraco silencioso: um arquivo que nenhuma parte pega deixa de rodar, e o CI
segue verde. Aqui as partes, coletadas como o CI as chama, têm de somar a suíte inteira.
"""

import shlex
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
import yaml

_BACKEND = Path(__file__).resolve().parents[1]
_CI = _BACKEND.parent / ".github" / "workflows" / "ci.yml"


pytestmark = pytest.mark.integration  # sobe o pytest de verdade (D-751)


def _job() -> dict:
    return yaml.safe_load(_CI.read_text(encoding="utf-8"))["jobs"]["e2e"]


def _casos(argumentos: str) -> list[str]:
    fim = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider"]
        + ["-o", "addopts=", *shlex.split(argumentos)],
        cwd=_BACKEND,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    assert fim.returncode == 0, fim.stdout + fim.stderr
    return [linha for linha in fim.stdout.splitlines() if "::" in linha]


def test_as_partes_somam_a_suite_inteira_sem_repetir():
    partes = [parte["testes"] for parte in _job()["strategy"]["matrix"]["include"]]
    with ThreadPoolExecutor() as juntos:
        inteira, *divididas = juntos.map(_casos, ["e2e", *partes])

    assert inteira
    assert Counter(caso for parte in divididas for caso in parte) == Counter(inteira)


def test_cada_maquina_roda_a_sua_parte():
    comandos = [passo["run"] for passo in _job()["steps"] if "pytest" in passo.get("run", "")]

    assert comandos == ["pytest ${{ matrix.testes }}"]
