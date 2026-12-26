"""A conta que leva a região do bruto antigo ao novo, passando pela live (RN-72)."""

import pytest
from app.domain.corte.ancora_da_regiao import levar_ao_novo_bruto, para_bruto, para_live

INTEIRO = [(100.0, 200.0)]


def regiao(inicio, fim, **config):
    return {"inicio": inicio, "fim": fim, "modo": "compartilhada", **config}


def test_ida_e_volta_no_mesmo_bruto_devolve_os_mesmos_numeros():
    trechos = [(150.123, 200.0), (100.0, 120.777)]
    for tempos in [(3.21, 9.87), (45.0, 60.001)]:
        assert para_bruto(para_live(*tempos, trechos), trechos) == [tempos]


def test_o_vao_que_toca_em_outro_lugar_nao_entra_na_regiao():
    # 100–110 e 130–140 tocam colados, e 110–130 toca depois.
    trechos = [(100.0, 110.0), (130.0, 140.0), (110.0, 130.0)]
    assert para_live(5.0, 15.0, trechos) == [(105.0, 110.0), (130.0, 135.0)]


def test_a_regiao_que_passa_do_fim_continua_passando():
    levadas = levar_ao_novo_bruto([regiao(90.0, 100.04)], [], INTEIRO, [(90.0, 200.0)])
    assert [(r["inicio"], r["fim"]) for r in levadas.regioes] == [(100.0, 110.0)]
    de_volta = levar_ao_novo_bruto(
        levadas.regioes, levadas.ancoradas, [(90.0, 200.0)], [(100.0, 230.0)]
    )
    assert [(r["inicio"], r["fim"]) for r in de_volta.regioes] == [(90.0, 100.04)]


def test_a_sobra_que_so_pisca_nao_vira_regiao():
    levadas = levar_ao_novo_bruto([regiao(10.0, 20.0)], [], INTEIRO, [(119.95, 200.0)])
    assert levadas.regioes == [] and levadas.sumiram == 1


def test_mesmo_bruto_devolve_a_lista_recebida_sem_tocar():
    regioes = [regiao(10.0, 20.0, full={"crop": {"x": 1}})]
    levadas = levar_ao_novo_bruto(regioes, [], INTEIRO, INTEIRO)
    assert levadas.regioes is regioes


def test_a_escondida_volta_com_a_configuracao_dela():
    marcada = regiao(10.0, 20.0, compartilhada={"telas": 1})
    sem = [(100.0, 105.0), (125.0, 200.0)]
    escondida = levar_ao_novo_bruto([marcada], [], INTEIRO, sem)
    assert escondida.regioes == []
    volta = levar_ao_novo_bruto([], escondida.ancoradas, sem, INTEIRO)
    assert volta.regioes == [marcada]
    assert (volta.sumiram, volta.encolheram) == (0, 0)


@pytest.mark.parametrize(("sai_ate", "encolheram"), [(110.5, 0), (111.0, 1)])
def test_encolher_so_se_avisa_a_partir_de_um_segundo(sai_ate, encolheram):
    levadas = levar_ao_novo_bruto([regiao(10.0, 20.0)], [], INTEIRO, [(sai_ate, 200.0)])
    assert levadas.encolheram == encolheram
