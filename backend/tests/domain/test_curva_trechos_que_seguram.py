"""RN-70: o trecho longo que segura é uma marca só, e a marca respeita o mínimo da regra."""

from __future__ import annotations

import random
from datetime import date

import pytest
from app.domain.publicacao.curva_de_retencao import CurvaDoVideo, marcar
from app.domain.publicacao.frente_ao_canal import TipoDeVideo, VideoMedido


def _marcar(perdas, *, ritmo, comeco=0.95, views=5000):
    pontos, atual = [comeco], comeco
    for i in range(1, 100):
        atual = max(0.0, atual - perdas.get(i, ritmo))
        pontos.append(atual)
    video = VideoMedido(TipoDeVideo.CORTE, 1000.0, date(2026, 10, 1), views, 40.0)
    return marcar(CurvaDoVideo(video, tuple(pontos)))


def test_o_trecho_longo_que_segura_e_uma_marca_so():
    """Quase parado de 0:30 a 6:30 e, depois, uma queda grande."""
    lento = dict.fromkeys(range(1, 65), 0.0017)
    queda = dict.fromkeys(range(65, 74), 0.03)
    marcas = _marcar({**lento, **queda}, ritmo=0.004)
    primeiro = marcas.seguram[0]
    assert (primeiro.inicio_seg, primeiro.fim_seg) == pytest.approx((30, 650), abs=20)
    assert primeiro.variacao == pytest.approx(-0.104, abs=0.01)
    assert not any(s.inicio_seg < 640 for s in marcas.seguram[1:])


def test_uma_queda_no_meio_separa_dois_trechos_que_seguram():
    parado = dict.fromkeys(range(1, 95), 0.0)
    seguram = _marcar({**parado, 50: 0.3}, ritmo=0.0).seguram
    assert [(s.inicio_seg, s.fim_seg, s.variacao) for s in seguram] == [(30, 490, 0), (510, 950, 0)]


def test_um_passo_de_acaso_no_meio_nao_parte_o_trecho():
    """Num passo só saíram 1,2 ponto a mais: com 500 pessoas, são 6."""
    perdas = {**dict.fromkeys(range(20, 60), 0.0), 40: 0.012}
    (trecho,) = _marcar(perdas, ritmo=0.008, views=500).seguram
    assert trecho.fim_seg - trecho.inicio_seg >= 390
    assert trecho.variacao == pytest.approx(-0.012)


def test_nenhuma_queda_marcada_fica_abaixo_dos_3_pontos():
    sorteio = random.Random(7)
    for _ in range(4000):
        perdas = {i: sorteio.choice([-0.01, 0, 0.001, 0.003, 0.012, 0.02]) for i in range(1, 100)}
        for queda in _marcar(perdas, ritmo=0, views=20_000).quedas:
            assert queda.variacao <= -0.03
