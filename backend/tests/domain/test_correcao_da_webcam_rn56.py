"""RN-56: quanto o bruto corrige sozinho, e a partir de onde."""

import pytest
from app.domain.projeto.correcao_da_webcam import PedacoDaCorrecao, dividir_na_virada
from app.domain.projeto.sincronia_da_live import Degrau

TRECHO = (100.0, 130.0)


def _dividir(degraus=(), inteira=0, trecho=TRECHO):
    pedacos = dividir_na_virada(trecho, [Degrau(*d) for d in degraus], inteira)
    return [(p.inicio_seg, p.fim_seg, p.atraso_ms) for p in pedacos]


@pytest.mark.parametrize(
    ("degrau_ms", "inteira", "corrige"),
    [
        (0, 733, 733),
        (0, -400, -400),
        (0, 300, 300),
        (0, 299, 0),
        (100, 0, 100),
        (400, 350, 750),
        (400, 200, 400),
        # O degrau que desfaz o atraso da live: ali a webcam está no tempo.
        (-700, 733, 0),
    ],
)
def test_quanto_se_corrige_e_o_mesmo_do_short(degrau_ms, inteira, corrige):
    degraus = [(0.0, 999.0, degrau_ms)] if degrau_ms else []
    assert _dividir(degraus, inteira) == [(100.0, 130.0, corrige)]


def test_o_trecho_se_divide_onde_o_atraso_comeca_e_acaba():
    assert _dividir([(110.0, 120.0, 500)]) == [
        (100.0, 110.0, 0),
        (110.0, 120.0, 500),
        (120.0, 130.0, 0),
    ]


def test_a_virada_que_nao_muda_o_valor_nao_divide():
    assert _dividir([(110.0, 999.0, 50)]) == [(100.0, 130.0, 0)]
    assert _dividir([(0.0, 110.0, 300), (110.0, 999.0, 300)]) == [(100.0, 130.0, 300)]


def test_antes_do_zero_da_live_nao_ha_imagem():
    assert _dividir(inteira=-400, trecho=(0.3, 50.0)) == [(0.3, 50.0, 0)]
    assert dividir_na_virada((0.4, 50.0), [], -400) == (PedacoDaCorrecao(0.4, 50.0, -400),)
