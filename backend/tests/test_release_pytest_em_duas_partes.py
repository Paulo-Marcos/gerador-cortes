"""O pytest da release roda em duas partes, e as duas somam a suíte inteira.

Num processo só, a suíte levou 40 min na 0.8.0. O `rodar_portao` do `bin/release.py`
passou a dividi-la pelo marcador `integration`, com cada parte em paralelo. O risco da
divisão é um teste ficar fora das duas sem ninguém notar. Por isso estes testes não
comparam o texto dos comandos: entregam os comandos da release ao pytest de verdade,
numa suíte de exemplo, e conferem o que cada parte recolhe.
"""

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

_RAIZ = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("release_duas_partes", _RAIZ / "bin" / "release.py")
release = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(release)

SUITE_DE_EXEMPLO = """
import pytest

def test_leve(): pass

@pytest.mark.integration
def test_pesado(): pass

@pytest.mark.parametrize("n", [1, pytest.param(2, marks=pytest.mark.integration)])
def test_so_um_caso_e_pesado(n): pass

@pytest.mark.skipif(False, reason="outra marca")
def test_com_outra_marca(): pass
"""


def _partes_do_pytest(monkeypatch) -> list[tuple[list[str], int]]:
    """Os comandos de pytest da release e o limite de tempo de cada um, sem rodar nenhum."""
    partes = []

    def anotar(comando, pasta=None, env=None, timeout=1800):
        if "pytest" in comando:
            partes.append((comando, timeout))
        return ""

    monkeypatch.setattr(release, "rodar", anotar)
    monkeypatch.setattr(release, "executavel", lambda nome: nome)
    release.rodar_portao()
    return partes


def _recolhidos(comando: list[str], pasta: Path) -> list[str]:
    feito = subprocess.run(
        [*comando, "--collect-only"],
        cwd=pasta,
        env={**os.environ, "PYTEST_ADDOPTS": "", "PYTHONUTF8": "1"},
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert feito.returncode == 0, feito.stdout + feito.stderr
    return [linha for linha in feito.stdout.splitlines() if "::" in linha]


def test_as_partes_somam_a_suite_sem_repetir_nem_perder_teste(monkeypatch, tmp_path):
    (tmp_path / "pytest.ini").write_text("[pytest]\nmarkers =\n    integration: pesado\n", "utf-8")
    (tmp_path / "test_exemplo.py").write_text(SUITE_DE_EXEMPLO, "utf-8")
    suite = _recolhidos([sys.executable, "-m", "pytest", "-q"], tmp_path)
    assert len(suite) == 5

    partes = [_recolhidos(comando, tmp_path) for comando, _ in _partes_do_pytest(monkeypatch)]

    assert all(partes), "uma das partes não recolhe nada"
    assert sorted(sum(partes, [])) == sorted(suite)


def test_cada_parte_tem_o_proprio_limite_de_uma_hora(monkeypatch):
    assert [limite for _, limite in _partes_do_pytest(monkeypatch)] == [3600, 3600]


@pytest.mark.parametrize(("reprovada", "rodadas"), [("not integration", 1), ("integration", 2)])
def test_parte_reprovada_para_a_release_e_diz_qual_foi(monkeypatch, reprovada, rodadas):
    chamadas = []

    def executar(comando, **_):
        if "pytest" not in comando:
            return subprocess.CompletedProcess(comando, 0, "", "")
        chamadas.append(comando)
        falhou = reprovada in comando
        saida = "FAILED tests/test_x.py::test_y" if falhou else ""
        return subprocess.CompletedProcess(comando, int(falhou), saida, "")

    monkeypatch.setattr(release.subprocess, "run", executar)
    monkeypatch.setattr(release, "executavel", lambda nome: pytest.fail("seguiu para o frontend"))

    with pytest.raises(release.ErroDeRelease) as erro:
        release.rodar_portao()

    assert f"-m {reprovada} " in str(erro.value).replace('"', "").replace("'", "")
    assert "FAILED tests/test_x.py::test_y" in str(erro.value)
    assert len(chamadas) == rodadas
