"""RN-56: o bruto corrigido ficou no tempo, ainda está fora, ou não deu para dizer."""

import pytest
from app.domain.projeto.conferencia_do_bruto import (
    JANELAS_MAXIMAS,
    JANELAS_MINIMAS,
    Situacao,
    achar_trecho_com_fala,
    avaliar,
    listar_janelas_do_bruto,
)

from tests.services.test_webcam_atrasada_a_live_toda import _live


@pytest.mark.parametrize(
    ("lag", "normal_ms", "situacao", "sobra_ms"),
    [
        (0, None, Situacao.NO_TEMPO, 0),
        (-3, None, Situacao.NO_TEMPO, 100),
        # 133 ms são o viés deste rosto, e não atraso: aparecem no trecho certo também.
        (-8, 133, Situacao.NO_TEMPO, 134),
        (-9, 0, Situacao.FORA, 300),
        (9, 0, Situacao.FORA, -300),
        # Passando do viés, a live inteira estava atrasada: não é régua para nada.
        (0, 700, Situacao.NO_TEMPO, 0),
    ],
)
def test_a_sobra_desconta_o_vies_do_rosto(lag, normal_ms, situacao, sobra_ms):
    lida = avaliar(_live(lag, 1, quantas=30), normal_ms)
    assert lida.situacao is situacao
    assert lida.sobra_ms == pytest.approx(sobra_ms, abs=34)


def test_pouca_fala_nao_da_veredito():
    assert avaliar([], None).situacao is Situacao.NAO_DEU
    assert avaliar(_live(0, 1, quantas=JANELAS_MINIMAS - 1), None).situacao is Situacao.NAO_DEU
    assert avaliar(_live(0, 1, quantas=JANELAS_MINIMAS), None).situacao is Situacao.NO_TEMPO


def test_so_ruido_quase_nunca_vira_veredito():
    brutos = [avaliar(_live(None, seed, quantas=20), None) for seed in range(100)]
    assert sum(b.situacao is not Situacao.NAO_DEU for b in brutos) <= 4


def test_mede_so_onde_corrigiu_e_nao_sem_fim():
    # Pedaço de menos de 20 s não tem janela que caiba nele.
    assert listar_janelas_do_bruto([(0.0, 15.0), (30.0, 75.0)]) == [30.0, 50.0]
    muitas = listar_janelas_do_bruto([(0.0, 3600.0)])
    assert len(muitas) == JANELAS_MAXIMAS and muitas == sorted(set(muitas))
    assert muitas[-1] > 3400


def test_o_trecho_para_ouvir_e_o_de_fala_mais_clara():
    janelas = _live(None, 3, quantas=5)
    clara = _live(0, 4, quantas=1)[0]
    juntas = [*janelas, type(clara)(777.0, tuple(5 * v for v in clara.curva))]
    assert achar_trecho_com_fala(juntas) == 777.0
    assert achar_trecho_com_fala([]) is None
