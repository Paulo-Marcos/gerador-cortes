"""Env com erro de digitação não desliga as proteções do worker (D-1341).

`RENDER_WATCHDOG_MIN=quinze` virava `NaN`, e nenhuma comparação com `NaN` é
verdadeira: o watchdog da D-440 parava de matar render preso, sem aviso. O mesmo
valia para `REMOTION_OVERLAY_PARALLEL` e `WORKER_MIN_FREE_MEM_MB`, que passavam a
negar todo job concorrente.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

RENDERER = Path(__file__).resolve().parents[3] / "video-renderer"
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node não está no PATH")

NOMES = ("RENDER_WATCHDOG_MIN", "REMOTION_OVERLAY_PARALLEL", "WORKER_MIN_FREE_MEM_MB")
SONDA = """
const { criarAgenda } = require("./worker/agenda.js");
const { limiteDoWatchdogMs } = require("./worker/processos.js");
require("os").freemem = () => 4096 * 1024 * 1024;
const cabe = (ativos) =>
  criarAgenda(new Map(Array.from({ length: ativos }, (_, i) => [i, { category: "overlay" }])))
    .canStartJob({ category: "overlay" });
console.log(JSON.stringify({ watchdog: limiteDoWatchdogMs() / 60000, cabe: [1, 2, 3].map(cabe) }));
"""


def _ler(**env: str) -> tuple[dict, str]:
    limpo = {k: v for k, v in os.environ.items() if k not in NOMES}
    feito = subprocess.run(
        ["node", "-e", SONDA], cwd=RENDERER, env={**limpo, **env},
        capture_output=True, text=True, encoding="utf-8", timeout=60, check=True,
    )  # fmt: skip
    return json.loads(feito.stdout.splitlines()[-1]), feito.stderr


def test_sem_env_valem_os_padroes():
    lido, _ = _ler()
    assert lido == {"watchdog": 15, "cabe": [True, False, False]}


@pytest.mark.parametrize("nome", NOMES)
def test_valor_invalido_cai_no_padrao_e_avisa(nome):
    lido, avisos = _ler(**{nome: "quinze"})
    assert lido == {"watchdog": 15, "cabe": [True, False, False]}
    assert nome in avisos


def test_valor_valido_continua_valendo():
    lido, _ = _ler(RENDER_WATCHDOG_MIN="40", REMOTION_OVERLAY_PARALLEL="3")
    assert lido == {"watchdog": 40, "cabe": [True, True, False]}


def test_zero_segue_como_antes():
    """0 no watchdog é 1 minuto; 0 no paralelismo é um overlay por vez."""
    lido, _ = _ler(RENDER_WATCHDOG_MIN="0", REMOTION_OVERLAY_PARALLEL="0")
    assert lido == {"watchdog": 1, "cabe": [False, False, False]}
