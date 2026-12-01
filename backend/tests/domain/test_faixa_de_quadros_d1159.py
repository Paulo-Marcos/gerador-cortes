"""D-1159: quantos quadros a filmstrip do editor leva e de quanto em quanto tempo.

A filmstrip (DIRECAO §7.3) mostra a mesma janela da onda: o corte com o respiro.
O plano decide o tamanho do sprite antes de chamar o ffmpeg, e é ele que segura o
custo numa live longa.
"""

import pytest
from app.domain.corte.faixa_de_quadros import (
    ALTURA_DO_QUADRO,
    LARGURA_DO_QUADRO,
    PASSO_MINIMO_SEG,
    QUADROS_MAXIMOS,
    planejar_faixa,
)


def test_janela_curta_tem_um_quadro_a_cada_passo_minimo():
    plano = planejar_faixa(60.0)

    assert plano.quantidade == 60 // PASSO_MINIMO_SEG
    assert plano.passo_seg == pytest.approx(PASSO_MINIMO_SEG)


def test_janela_longa_bate_no_teto_e_alarga_o_passo():
    # Duas horas de janela pediriam 3.600 quadros; o sprite passaria do limite do
    # JPEG (65.535 px) e o ffmpeg trabalharia à toa por quadros que a tela não mostra.
    plano = planejar_faixa(7200.0)

    assert plano.quantidade == QUADROS_MAXIMOS
    assert plano.passo_seg == pytest.approx(7200.0 / QUADROS_MAXIMOS)
    assert plano.quantidade * LARGURA_DO_QUADRO < 65_535


def test_os_quadros_cobrem_a_janela_inteira():
    plano = planejar_faixa(95.0)

    assert plano.quantidade * plano.passo_seg == pytest.approx(95.0)


@pytest.mark.parametrize("duracao", [0.0, -3.0, 0.4])
def test_janela_vazia_ou_suja_ainda_tem_um_quadro(duracao):
    # A duração vem do banco e pode vir zerada; a faixa não pode cair por isso.
    plano = planejar_faixa(duracao)

    assert plano.quantidade == 1
    assert plano.passo_seg > 0


def test_o_quadro_tem_o_formato_do_video():
    plano = planejar_faixa(60.0)

    assert (plano.largura, plano.altura) == (LARGURA_DO_QUADRO, ALTURA_DO_QUADRO)
    assert LARGURA_DO_QUADRO / ALTURA_DO_QUADRO == pytest.approx(16 / 9)
