"""RN-60: o que pode virar passagem, quando dois temas são o mesmo e que fala se copia."""

import math

import pytest
from app.domain.compartilhado.erros import PedidoInvalido
from app.domain.passagem.passagem_guardada import (
    Intervalo,
    chave_do_tema,
    intervalo_da_passagem,
    nome_do_tema,
)
from app.domain.projeto.fala_do_intervalo import fala_do_intervalo

_CORTE = Intervalo(100.0, 200.0)


def _intervalo(inicio: float, fim: float, live: float = 1000.0) -> Intervalo:
    return intervalo_da_passagem(inicio, fim, corte=_CORTE, duracao_da_live_seg=live)


def test_o_intervalo_fica_no_milissegundo():
    assert _intervalo(110.00049, 120.1234) == Intervalo(110.0, 120.123)


def test_o_intervalo_pode_passar_da_borda_do_corte():
    # A ideia pode começar um pouco antes do corte.
    assert _intervalo(90, 210) == Intervalo(90, 210)


@pytest.mark.parametrize(
    ("inicio", "fim", "mensagem"),
    [
        (150, 150, "depois do início"),
        (150, 140, "depois do início"),
        (-1, 150, "tempos da live"),
        (math.nan, 150, "tempos da live"),
        (150, math.inf, "tempos da live"),
        (150, 1002, "fim da live, que tem 00:16:40"),
        (10, 100, "passar por este corte"),
        (200, 210, "passar por este corte"),
    ],
)
def test_intervalo_invalido_diz_o_que_corrigir(inicio, fim, mensagem):
    with pytest.raises(PedidoInvalido, match=mensagem):
        _intervalo(inicio, fim)


def test_live_de_duracao_desconhecida_nao_barra_o_fim():
    assert _intervalo(150, 5000, live=0).fim_seg == 5000


def test_caixa_acento_e_espaco_nao_fazem_outro_tema():
    assert chave_do_tema(" PLATAO ") == chave_do_tema("Platão")
    assert chave_do_tema("política  internacional") == chave_do_tema("Politica Internacional")
    assert chave_do_tema("Platão") != chave_do_tema("Plotino")


def test_o_nome_do_tema_guarda_a_escrita_do_operador():
    assert nome_do_tema("  Política   internacional ") == "Política internacional"


@pytest.mark.parametrize("texto", ["", "   ", "x" * 81])
def test_nome_de_tema_vazio_ou_longo_demais_e_recusado(texto):
    with pytest.raises(PedidoInvalido):
        nome_do_tema(texto)


_COM_PALAVRAS = [
    # Fora de ordem de propósito: a fala sai na ordem da live.
    {
        "start": 13.0,
        "end": 16.0,
        "texto": "quatro cinco",
        "palavras": [
            {"texto": "quatro", "inicio_seg": 13.0},
            {"texto": "cinco", "inicio_seg": 14.0},
        ],
    },
    {
        "inicio": "00:00:10.000",
        "fim": "00:00:13.000",
        "texto": "um dois &gt;&gt;três",
        "palavras": [
            {"texto": "um", "inicio_seg": 10.0},
            {"texto": "dois", "inicio_seg": 11.0},
            {"texto": "&gt;&gt;três", "inicio_seg": 12.0},
        ],
    },
]


def test_a_fala_e_cortada_na_palavra():
    assert fala_do_intervalo(_COM_PALAVRAS, 11.0, 14.0) == "dois >>três quatro"


def test_sem_tempo_por_palavra_o_tempo_e_repartido_na_linha():
    linhas = [{"start": 0.0, "end": 4.0, "texto": "a b c d"}]
    assert fala_do_intervalo(linhas, 1.0, 3.0) == "b c"


def test_intervalo_sem_fala_fica_vazio():
    assert fala_do_intervalo(_COM_PALAVRAS, 50.0, 60.0) == ""
    assert fala_do_intervalo([], 0.0, 60.0) == ""
