"""RN-64: a regra da parte com sincronia própria, sem banco nem ffmpeg."""

import json

import pytest
from app.domain.compartilhado.erros import PedidoInvalido
from app.domain.corte.sincronia_por_parte import (
    PARTES_MAXIMAS,
    ParteDaSincronia,
    Pedaco,
    gravar_partes,
    ler_partes,
    planejar_trecho,
    recortar_nos_trechos,
    validar_partes,
)


def _parte(inicio, fim, atraso=700, alvo="webcam"):
    return ParteDaSincronia(inicio, fim, atraso, alvo)


def _pedido(inicio, fim, atraso=700, alvo="webcam"):
    return {"inicio_seg": inicio, "fim_seg": fim, "atraso_ms": atraso, "alvo": alvo}


def _planejar(trecho, partes, automatico=0, inteiro=0):
    return planejar_trecho(
        trecho, partes, atraso_automatico_ms=automatico, ajuste_inteiro_ms=inteiro
    )


# ─── precedência ─────────────────────────────────────────────────────────────


def test_a_parte_a_mao_vence_a_automatica_so_no_intervalo_dela():
    assert _planejar((0.0, 60.0), [_parte(20.0, 30.0, -200)], automatico=733) == [
        Pedaco(0.0, 20.0, 733, "webcam"),
        Pedaco(20.0, 30.0, -200, "webcam"),
        Pedaco(30.0, 60.0, 733, "webcam"),
    ]


def test_a_automatica_nao_se_soma_a_parte_da_imagem_toda():
    pedacos = _planejar((0.0, 30.0), [_parte(0.0, 30.0, 500, "imagem")], automatico=733)
    assert pedacos == [Pedaco(0.0, 30.0, 500, "imagem")]


def test_o_ajuste_inteiro_nao_se_soma_ao_da_parte():
    # A voz do corte anda 300 ms depois; para a parte valer 700, a imagem anda os outros 400.
    pedacos = _planejar((0.0, 60.0), [_parte(20.0, 30.0, 700, "imagem")], inteiro=300)
    assert pedacos == [Pedaco(20.0, 30.0, 400, "imagem")]


def test_parte_igual_ao_ajuste_inteiro_nao_cola_nada():
    assert _planejar((0.0, 60.0), [_parte(20.0, 30.0, 300, "imagem")], inteiro=300) == []


def test_parte_em_zero_sai_como_na_live():
    desligada = [_parte(20.0, 30.0, 0)]
    # Desliga a automática no intervalo...
    assert _planejar((20.0, 30.0), desligada, automatico=733) == []
    # ...e, com ajuste inteiro, a imagem TODA acompanha a voz de volta, não só a câmera.
    assert _planejar((0.0, 60.0), desligada, inteiro=300) == [Pedaco(20.0, 30.0, -300, "imagem")]


def test_duas_partes_com_valores_opostos():
    partes = [_parte(5.0, 10.0, 700, "imagem"), _parte(10.0, 12.0, -500, "tela")]
    assert _planejar((0.0, 60.0), partes) == [
        Pedaco(5.0, 10.0, 700, "imagem"),
        Pedaco(10.0, 12.0, -500, "tela"),
    ]


def test_sem_parte_fica_so_a_automatica():
    assert _planejar((0.0, 60.0), [], automatico=733) == [Pedaco(0.0, 60.0, 733, "webcam")]
    assert _planejar((0.0, 60.0), []) == []


def test_a_parte_so_entra_onde_o_bruto_a_mostra():
    # Os trechos podem estar fora de ordem (arranjo de blocos): o recorte segue a deles.
    trechos = [(50.0, 60.0), (0.0, 20.0)]
    assert recortar_nos_trechos([_parte(10.0, 55.0)], trechos) == [
        _parte(50.0, 55.0),
        _parte(10.0, 20.0),
    ]


# ─── o que se grava ──────────────────────────────────────────────────────────


def test_o_pedido_vira_partes_em_ordem_e_volta_igual_do_banco():
    partes = validar_partes([_pedido(50.0, 60.0, -500, "tela"), _pedido(10.0, 20.0)])
    assert partes == [_parte(10.0, 20.0), _parte(50.0, 60.0, -500, "tela")]
    assert ler_partes(gravar_partes(partes)) == partes


@pytest.mark.parametrize(
    ("pedido", "motivo"),
    [
        ([_pedido(10.0, 20.0), _pedido(19.0, 30.0)], "se cruzam em 00:00:19"),
        ([_pedido(10.0, 10.2)], "meio segundo"),
        ([_pedido(20.0, 10.0)], "meio segundo"),
        ([_pedido(10.0, 20.0, 10_001)], "10 segundos"),
        ([_pedido(10.0, 20.0, 100, "voz")], "ilegível"),
        ([_pedido(float("nan"), 20.0)], "ilegível"),
        ([_pedido(10.0, float("inf"))], "ilegível"),
        ([_pedido(n * 10.0, n * 10.0 + 5) for n in range(PARTES_MAXIMAS + 1)], "até 20"),
    ],
)
def test_o_que_nao_cabe_e_recusado_com_o_motivo(pedido, motivo):
    with pytest.raises(PedidoInvalido, match=motivo):
        validar_partes(pedido)


def test_partes_encostadas_sao_aceitas():
    assert len(validar_partes([_pedido(10.0, 20.0), _pedido(20.0, 30.0, -500)])) == 2


@pytest.mark.parametrize("coluna", [None, "", "[]", "nao e json", json.dumps([{"alvo": "webcam"}])])
def test_coluna_vazia_ou_ilegivel_e_nenhuma_parte(coluna):
    assert ler_partes(coluna) == []
