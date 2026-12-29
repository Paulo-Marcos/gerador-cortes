"""O ponta a ponta do CI roda em duas fatias, e nenhum arquivo fica de fora (D-1352).

Numa fila só, os 287 casos levavam 13 min 37 s. A primeira fatia cita os seus
arquivos; a segunda é "a suíte toda menos esses". Assim um arquivo novo cai na
segunda sem ninguém editar o workflow.
"""

from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[2]
CI = RAIZ / ".github" / "workflows" / "ci.yml"
SUITE = "e2e"
IGNORAR = "--ignore="


def _job() -> dict:
    return yaml.safe_load(CI.read_text(encoding="utf-8"))["jobs"]["e2e"]


def _alvos() -> list[list[str]]:
    return [fatia["alvo"].split() for fatia in _job()["strategy"]["matrix"]["include"]]


def _citados_e_resto() -> tuple[list[str], list[str]]:
    citados, resto = _alvos()
    return citados, resto


def test_cada_fatia_roda_ate_o_fim_mesmo_com_a_outra_vermelha():
    assert _job()["strategy"]["fail-fast"] is False


def test_o_passo_roda_o_alvo_da_fatia():
    passo = next(p for p in _job()["steps"] if p.get("name") == "Run pytest e2e")

    assert passo["run"] == "pytest ${{ matrix.alvo }}"


def test_o_resto_e_a_suite_toda_menos_o_que_a_primeira_fatia_cita():
    citados, resto = _citados_e_resto()

    assert resto[0] == SUITE
    assert resto[1:] == [IGNORAR + arquivo for arquivo in citados]


def test_a_primeira_fatia_cita_so_arquivos_que_existem():
    citados, _ = _citados_e_resto()

    assert citados and len(citados) == len(set(citados))
    for arquivo in citados:
        assert (RAIZ / "backend" / arquivo).is_file(), arquivo
