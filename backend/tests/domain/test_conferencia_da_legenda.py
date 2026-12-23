"""RN-56: o veredito da legenda contra a voz, e quando não dá para ter um."""

import random

import pytest
from app.domain.short.conferencia_da_legenda import (
    LIMIAR_MS,
    Motivo,
    Padrao,
    Situacao,
    conferir,
    palavras_das_captions,
)
from app.domain.short.transcricao_fiel import Palavra

_VOCABULARIO = [f"palavra{i}" for i in range(60)]


def _fala(total=60, desvio=lambda _i: 0.0) -> list[Palavra]:
    """Uma palavra a cada meio segundo; `desvio` em segundos, por índice."""
    return [
        Palavra(_VOCABULARIO[i], i * 0.5 + desvio(i), i * 0.5 + desvio(i) + 0.3)
        for i in range(total)
    ]


def test_mesmo_tempo_dos_dois_lados_esta_sincronizada():
    veredito = conferir(_fala(), _fala())

    assert veredito.situacao == Situacao.SINCRONIZADA
    assert veredito.motivo is None
    assert (veredito.palavras_casadas, veredito.palavras_da_legenda) == (60, 60)


@pytest.mark.parametrize(("atraso_da_voz", "sentido"), [(0.35, 350), (-0.35, -350)])
def test_desvio_igual_no_short_inteiro_e_constante(atraso_da_voz, sentido):
    """Positivo: a voz vem depois, então a legenda está adiantada."""
    veredito = conferir(_fala(), _fala(desvio=lambda _i: atraso_da_voz))

    assert veredito.situacao == Situacao.FORA
    assert veredito.padrao == Padrao.CONSTANTE
    assert veredito.desvio_ms == sentido
    assert veredito.comeca_em_seg == 0.0


def test_desvio_que_cresce_diz_onde_passa_do_aceitavel():
    # 10 ms por palavra: chega a 200 ms na palavra 20 (10 s) e a 590 no fim.
    veredito = conferir(_fala(), _fala(desvio=lambda i: i * 0.01))

    assert veredito.padrao == Padrao.CRESCE
    assert veredito.comeca_em_seg == pytest.approx(10.5, abs=1)
    assert veredito.desvio_ms == pytest.approx(575, abs=20)


def test_so_um_trecho_fora():
    veredito = conferir(_fala(), _fala(desvio=lambda i: 0.4 if 20 <= i < 35 else 0.0))

    assert veredito.padrao == Padrao.TRECHO
    assert veredito.comeca_em_seg == pytest.approx(10.0, abs=1)


@pytest.mark.parametrize(("ms", "esperada"), [(-1, Situacao.SINCRONIZADA), (1, Situacao.FORA)])
def test_o_limiar_e_a_fronteira(ms, esperada):
    voz = _fala(desvio=lambda _i: (LIMIAR_MS + ms) / 1000)

    assert conferir(_fala(), voz).situacao == esperada


def test_palavras_mal_ouvidas_isoladas_nao_acusam():
    veredito = conferir(_fala(), _fala(desvio=lambda i: 0.9 if i % 6 == 0 else 0.0))

    assert veredito.situacao == Situacao.SINCRONIZADA


def test_o_limiar_separa_o_erro_do_asr_do_defeito():
    """A simulação que justifica os 200 ms: erro de 160 ms por palavra e 60 de resíduo."""
    sorteio = random.Random(7)

    def rodada(desvio_ms):
        ruido = [sorteio.gauss(0, 160) for _ in range(60)]
        voz = _fala(desvio=lambda i: (desvio_ms + ruido[i]) / 1000)
        return conferir(_fala(), voz).situacao == Situacao.FORA

    assert sum(rodada(60) for _ in range(200)) <= 20
    assert sum(rodada(350) for _ in range(200)) >= 198


def test_grafia_diferente_ainda_casa():
    legenda = [Palavra(t, i, i + 0.5) for i, t in enumerate("Não é só isso ninguém viu".split())]
    voz = [Palavra(t, i, i + 0.5) for i, t in enumerate("nao e so isso, NINGUÉM viu!".split())]

    veredito = conferir(legenda * 1 + _fala_a_partir_de(10), voz + _fala_a_partir_de(10))

    assert veredito.palavras_casadas == 16


def _fala_a_partir_de(inicio: float) -> list[Palavra]:
    return [Palavra(p.texto, p.inicio_seg + inicio, p.fim_seg + inicio) for p in _fala(10)]


def test_palavra_curta_sozinha_nao_casa():
    """ "que" bate com qualquer outro "que": sozinho, não prova o instante."""
    legenda = [Palavra(p, i, i + 1) for i, p in enumerate(["que", "aaaa"] * 10)]
    voz = [Palavra(p, i, i + 1) for i, p in enumerate(["que", "bbbb"] * 10)]

    assert conferir(legenda, voz).palavras_casadas == 0


@pytest.mark.parametrize(
    ("legenda", "voz", "motivo"),
    [
        ([], _fala(), Motivo.SEM_LEGENDA),
        (_fala(), [], Motivo.SEM_FALA),
        (_fala(7), _fala(7), Motivo.POUCAS_PALAVRAS),
        # Metade das palavras é pouco para falar pelo resto.
        (_fala(), _fala()[::3], Motivo.POUCAS_PALAVRAS),
        # Casou o começo inteiro e nada do último terço (música por cima do fim).
        (_fala(), _fala(38), Motivo.POUCAS_PALAVRAS),
    ],
)
def test_sem_prova_nao_diz_sincronizada(legenda, voz, motivo):
    veredito = conferir(legenda, voz)

    assert veredito.situacao == Situacao.SEM_MEDIDA
    assert veredito.motivo == motivo


def test_captions_do_render_voltam_a_palavras():
    captions = [{"text": " oi", "startMs": 1200, "endMs": 1500, "timestampMs": 1350}]

    assert palavras_das_captions(captions) == [Palavra("oi", 1.2, 1.5)]
