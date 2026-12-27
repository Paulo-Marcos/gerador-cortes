"""RN-80 (D-1344): do tempo que o avaliador escreveu ao ponto da live."""

import pytest
from app.domain.corte.motivos_na_live import ligar_a_live

TRECHOS = [(100.0, 110.0), (120.0, 140.0)]


def _ponto(momento: object, trechos=TRECHOS) -> float | None:
    return ligar_a_live([{"momento": momento}], trechos)[0]["live_seg"]


@pytest.mark.parametrize(
    ("momento", "ponto"),
    [
        ("00:07", 105.0),
        ("00:15", 123.0),
        ("0:00:15", 123.0),
        ("[00:15]", 123.0),
        ("00:15-00:20", 123.0),
        # Logo depois da emenda (10 s), chega-se antes dela: em 108, e não em 118, que saiu.
        ("00:10", 108.0),
        ("00:00", 100.0),
        ("00:01", 100.0),
        # Passou do fim do bruto: o último instante dele.
        ("09:00", 140.0),
    ],
)
def test_chega_dois_segundos_antes_no_tempo_do_bruto(momento, ponto):
    assert _ponto(momento) == ponto


@pytest.mark.parametrize("momento", ["", None, "no fim", "+00:05", "[+00:05]", "+01:00:05"])
def test_sem_tempo_do_bruto_fica_sem_ponto(momento):
    assert _ponto(momento) is None


def test_sem_os_trechos_fica_sem_ponto():
    assert _ponto("00:15", []) is None


def test_segue_a_ordem_em_que_os_blocos_tocam():
    assert _ponto("00:07", [(200.0, 210.0), (100.0, 110.0)]) == 205.0
    assert _ponto("00:15", [(200.0, 210.0), (100.0, 110.0)]) == 103.0


def test_o_resto_do_motivo_vai_junto():
    motivo = {"tipo": "repeticao", "gravidade": "leve", "momento": "00:15", "descricao": "x"}
    assert ligar_a_live([motivo], TRECHOS) == [{**motivo, "live_seg": 123.0}]
