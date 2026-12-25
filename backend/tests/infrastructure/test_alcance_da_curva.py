"""A curva com um alcance maior contém, no meio, a de hoje."""

import numpy as np
from app.infrastructure.sincronia_da_boca import calcular_curva_de_correlacao


def test_a_curva_maior_traz_a_de_hoje_no_meio():
    acaso = np.random.default_rng(3)
    boca, voz = acaso.random(600), acaso.random(600)

    hoje = calcular_curva_de_correlacao(boca, voz)
    maior = calcular_curva_de_correlacao(boca, voz, 90)

    assert (len(hoje), len(maior)) == (91, 181)
    assert maior[45:-45] == hoje


def test_a_curva_maior_acha_a_voz_dois_segundos_depois():
    voz = np.random.default_rng(4).random(600)
    curva = calcular_curva_de_correlacao(np.roll(voz, -60), voz, 90)
    assert int(np.argmax(curva)) - 90 == 60
