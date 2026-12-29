"""Quanto a webcam do short ainda está fora, pela medida da live (RN-88)."""

import pytest
from app.domain.projeto.sincronia_da_live import Degrau
from app.domain.short.sincronia_automatica import (
    LIVE_INTEIRA_MINIMO_MS,
    PedacoAtrasado,
    Situacao,
    TrechoDoBruto,
    planejar,
)

JANELA = [(10.0, 30.0)]


def _planejar(degrau=0, inteira=0, *, janelas=JANELA, corrigidos=(), do_operador=()):
    return planejar(
        janelas,
        [TrechoDoBruto(100.0, 140.0, degrau, inteira)],
        degraus=[Degrau(0.0, 999.0, degrau)] if degrau else [],
        corrigidos=corrigidos,
        do_operador=do_operador,
    )


@pytest.mark.parametrize(
    ("degrau", "inteira", "situacao", "ms"),
    [
        (0, 733, Situacao.CORRIGE, 733),
        (0, -400, Situacao.CORRIGE, -400),
        (0, LIVE_INTEIRA_MINIMO_MS, Situacao.CORRIGE, 300),
        (0, 299, Situacao.POUCO, 299),
        (0, 0, Situacao.NO_TEMPO, 0),
        (100, 0, Situacao.CORRIGE, 100),
        (400, 350, Situacao.CORRIGE, 750),
        # Abaixo do limite, a live inteira não entra nem de carona no degrau.
        (400, 200, Situacao.CORRIGE, 400),
        # O degrau que desfaz o atraso da live: a webcam ali está no tempo.
        (-700, 733, Situacao.NO_TEMPO, 0),
    ],
)
def test_quanto_se_corrige(degrau, inteira, situacao, ms):
    plano = _planejar(degrau, inteira)
    assert (plano.situacao, plano.atraso_ms) == (situacao, ms)
    corrige = situacao is Situacao.CORRIGE
    assert plano.pedacos == ((PedacoAtrasado(10.0, 30.0, ms),) if corrige else ())


def test_o_que_o_bruto_ja_corrigiu_nao_soma():
    assert _planejar(700, corrigidos=[(100, 140)]).situacao is Situacao.JA_NO_BRUTO
    # O bruto tira o degrau; o atraso da live inteira ele não tira.
    assert _planejar(400, 350, corrigidos=[(100, 140)]).atraso_ms == 350


def test_so_o_pedaco_que_o_bruto_nao_corrigiu_anda():
    plano = _planejar(700, corrigidos=[(100, 120)])
    assert plano.pedacos == (PedacoAtrasado(20.0, 30.0, 700),)


def test_a_decisao_do_operador_no_corte_vence():
    plano = _planejar(0, 733, do_operador=[(115.0, 120.0)])
    assert plano.pedacos == (PedacoAtrasado(10.0, 15.0, 733), PedacoAtrasado(20.0, 30.0, 733))
    assert _planejar(0, 733, do_operador=[(0, 999)]).situacao is Situacao.AJUSTADO_NO_CORTE


def test_bruto_sem_registro_nao_e_mexido_se_podia_ja_estar_corrigido():
    assert _planejar(700, corrigidos=None).situacao is Situacao.BRUTO_SEM_REGISTRO
    # O atraso da live inteira nenhum bruto corrige sozinho: aí não há dúvida.
    assert _planejar(0, 733, corrigidos=None).atraso_ms == 733


def test_o_short_de_varias_fatias_so_corrige_a_atrasada():
    trechos = [
        TrechoDoBruto(100, 110),
        TrechoDoBruto(200, 220),
        TrechoDoBruto(300, 320),
    ]
    plano = planejar(
        [(5, 12), (28, 40)], trechos, degraus=[Degrau(150, 250, 500)], corrigidos=[], do_operador=[]
    )
    assert plano.pedacos == (PedacoAtrasado(10.0, 12.0, 500), PedacoAtrasado(28.0, 30.0, 500))


def test_trechos_vizinhos_com_o_mesmo_atraso_viram_um():
    trechos = [TrechoDoBruto(i * 50, i * 50 + 10, 0, 700) for i in range(4)]
    assert planejar(JANELA, trechos, corrigidos=[], do_operador=[]).pedacos == (
        PedacoAtrasado(10.0, 30.0, 700),
    )


@pytest.mark.parametrize(
    ("comeca", "no_bruto", "esperado"),
    [
        # O meio do trecho (120) está atrasado: o bruto adiantou também o começo, que era bom.
        (115.0, 500, (PedacoAtrasado(10.0, 15.0, -500),)),
        # O meio está bom: o bruto deixou o fim atrasado.
        (125.0, 0, (PedacoAtrasado(25.0, 30.0, 500),)),
    ],
)
def test_o_atraso_que_comeca_no_meio_do_trecho(comeca, no_bruto, esperado):
    plano = planejar(
        JANELA,
        [TrechoDoBruto(100.0, 140.0, no_bruto)],
        degraus=[Degrau(comeca, 999.0, 500)],
        corrigidos=[(100.0, 140.0)] if no_bruto else [],
        do_operador=[],
    )
    assert plano.pedacos == esperado
