"""Um pytest travado não segura o CI por 6 horas, e diz quem travou (D-1207).

No PR #437 um worker do pytest parou de responder no job do Windows, que não
tinha limite: rodou 6 h até o teto do GitHub, e o log não dizia qual teste era.
São dois limites. O do job corta o que quer que trave. O de cada teste, do
`faulthandler` do próprio pytest, despeja as pilhas e encerra o worker — e é o
encerramento que faz o xdist escrever o nome do culpado.
"""

import configparser
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

RAIZ = Path(__file__).resolve().parents[2]
CI = RAIZ / ".github" / "workflows" / "ci.yml"
PYTEST_INI = RAIZ / "backend" / "pytest.ini"

# Medido em 29/11/2026 em 60 execuções verdes do job do Windows: mediana 489 s,
# máximo 674 s. Na mais lenta delas, o maior intervalo entre dois resultados do
# mesmo worker foi de 54 s.
JOB_MAIS_LENTO_S = 674
MAIOR_ESPERA_DE_UM_TESTE_S = 54


def _limite_do_job_windows_s() -> int:
    job = yaml.safe_load(CI.read_text(encoding="utf-8"))["jobs"]["windows"]
    return job.get("timeout-minutes", 360) * 60  # sem a chave, o GitHub usa 360


def _ini() -> configparser.SectionProxy:
    leitor = configparser.ConfigParser(interpolation=None)
    leitor.read(PYTEST_INI, encoding="utf-8")
    return leitor["pytest"]


def test_job_do_windows_tem_limite_com_folga_sobre_a_duracao_normal():
    assert 2 * JOB_MAIS_LENTO_S <= _limite_do_job_windows_s() <= 60 * 60


def test_cada_teste_tem_limite_que_dispara_antes_do_limite_do_job():
    limite = _ini().getfloat("faulthandler_timeout", fallback=0)

    assert limite >= 3 * MAIOR_ESPERA_DE_UM_TESTE_S, "folga curta reprova teste só lento"
    assert limite + JOB_MAIS_LENTO_S < _limite_do_job_windows_s(), (
        "o job seria cancelado antes de o alarme do teste nomear o culpado"
    )


@pytest.mark.integration
def test_travamento_no_teardown_derruba_a_rodada_e_nomeia_o_teste(tmp_path):
    """Com o `pytest.ini` do repositório; só o prazo é encurtado.

    O teardown é o caso difícil: o teste já saiu como PASSED e a pilha mostra só
    a fixture. Sem `faulthandler_exit_on_timeout` a rodada continuaria presa.
    """
    (tmp_path / "pytest.ini").write_bytes(PYTEST_INI.read_bytes())
    (tmp_path / "test_trava.py").write_text(
        "import time\n"
        "import pytest\n\n"
        "@pytest.fixture\n"
        "def presa_no_fim():\n"
        "    yield\n"
        "    time.sleep(600)\n\n"
        "def test_que_trava_no_teardown(presa_no_fim):\n"
        "    pass\n",
        encoding="utf-8",
    )
    ambiente = {k: v for k, v in os.environ.items() if not k.startswith("PYTEST_")}
    comando = [sys.executable, "-m", "pytest", "-c", "pytest.ini", "test_trava.py"]
    comando += ["-n", "1", "-p", "no:cacheprovider", "-o", "faulthandler_timeout=5"]
    saida = tmp_path / "saida.log"

    # Em arquivo, não em pipe: no Windows um worker neto seguraria o pipe aberto
    # e o `timeout` não bastaria para devolver o controle.
    with saida.open("wb") as destino:
        codigo = subprocess.run(
            comando,
            cwd=tmp_path,
            env=ambiente,
            stdout=destino,
            stderr=subprocess.STDOUT,
            timeout=240,
        ).returncode

    texto = saida.read_text(encoding="utf-8", errors="replace")
    assert codigo != 0, texto
    assert "crashed while running 'test_trava.py::test_que_trava_no_teardown'" in texto
    assert "in presa_no_fim" in texto, "a pilha do ponto travado tem de ir para o log"
