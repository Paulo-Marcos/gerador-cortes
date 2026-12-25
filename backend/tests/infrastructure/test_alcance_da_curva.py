"""A curva com um alcance maior contém, no meio, a de hoje."""

from pathlib import Path

import numpy as np
from app.infrastructure import sincronia_da_boca
from app.infrastructure.sincronia_da_boca import calcular_curva_de_correlacao, medir_janela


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


def test_a_janela_e_medida_com_o_alcance_pedido(monkeypatch):
    acaso = np.random.default_rng(5)
    boca, voz = acaso.random((600, 4, 4)), acaso.random(600)
    caixa = (0, 0, 4, 4)
    monkeypatch.setattr(sincronia_da_boca, "_quadros_cinza", lambda *_: {caixa: boca})
    monkeypatch.setattr(sincronia_da_boca, "_recorte_da_boca", lambda quadros: quadros)
    monkeypatch.setattr(sincronia_da_boca, "_energia_da_voz", lambda *_: voz)

    def alcance(*pedido: int) -> int:
        return len(medir_janela(Path("live.mkv"), 60.0, caixa, *pedido)) // 2

    assert (alcance(), alcance(90)) == (45, 90)
