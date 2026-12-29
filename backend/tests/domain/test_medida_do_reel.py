"""RN-87: as views de cada Reel na mesma idade, e quando não há medida."""

from datetime import datetime, timedelta

import pytest
from app.domain.publicacao.medida_do_reel import (
    Leitura,
    ainda_pode_medir,
    precisa_ler,
    views_na_idade,
)

NO_AR = datetime(2026, 12, 1, 12)


def _aos(dias: float, views: int) -> Leitura:
    return Leitura(NO_AR + timedelta(days=dias), views)


def test_leitura_exata_no_setimo_dia_vale_ela_mesma():
    assert views_na_idade(NO_AR, [_aos(6, 900), _aos(7, 1000), _aos(8, 1100)]) == 1000


def test_sem_leitura_no_dia_exato_o_valor_sai_das_duas_vizinhas():
    # Faltam 7 - 6,5 = meio dia de dois: um quarto do caminho entre 1.000 e 1.400.
    assert views_na_idade(NO_AR, [_aos(6.5, 1000), _aos(8.5, 1400)]) == 1100


def test_a_ordem_das_leituras_nao_importa():
    assert views_na_idade(NO_AR, [_aos(8.5, 1400), _aos(1, 10), _aos(6.5, 1000)]) == 1100


@pytest.mark.parametrize(
    "leituras",
    [
        pytest.param([], id="nunca lido"),
        pytest.param([_aos(3, 500), _aos(6, 900)], id="ainda novo"),
        pytest.param([_aos(9, 1000), _aos(10, 1100)], id="ja era velho na instalacao"),
        pytest.param([_aos(5, 800), _aos(8.1, 1200)], id="app fechado por mais de tres dias"),
    ],
)
def test_sem_leituras_proximas_fica_sem_medida(leituras):
    assert views_na_idade(NO_AR, leituras) is None


def test_tres_dias_de_app_fechado_ainda_valem():
    assert views_na_idade(NO_AR, [_aos(5.5, 850), _aos(8.5, 1150)]) == 1000


@pytest.mark.parametrize(
    ("leituras", "hoje", "pode"),
    [
        ([], 2, True),  # nem completou a semana
        ([_aos(6, 900)], 8, True),  # a leitura de amanhã fecha a conta
        ([_aos(6, 900)], 9.5, False),  # a próxima já viria longe demais
        ([], 8, False),  # sem leitura antes, nada fecha
        ([_aos(5, 900), _aos(8.5, 950)], 9, False),  # as vizinhas estão longe
    ],
)
def test_quando_ainda_da_para_esperar_a_medida(leituras, hoje, pode):
    assert ainda_pode_medir(NO_AR, leituras, NO_AR + timedelta(days=hoje)) is pode


def test_le_uma_vez_por_dia_ate_os_trinta_dias():
    dia_5 = NO_AR + timedelta(days=5)
    assert precisa_ler(NO_AR, None, dia_5)
    assert precisa_ler(NO_AR, dia_5 - timedelta(hours=23), dia_5)
    assert not precisa_ler(NO_AR, dia_5 - timedelta(hours=2), dia_5)
    assert not precisa_ler(NO_AR, None, NO_AR + timedelta(days=31))
