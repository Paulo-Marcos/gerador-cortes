"""A auto-legenda conta o tempo PLANEJADO do bruto; o arquivo dura um pouco mais."""

import pytest
from app.domain.short.transcricao_fiel import Palavra, alinhar_ao_bruto


def _inicios(tempos, **dados) -> list[float]:
    padrao = {"duracoes": [10.0] * 3, "duracao_real_seg": 30.06, "audio_offset_ms": 0}
    palavras = [Palavra("p", t, t + 0.2) for t in tempos]
    return [p.inicio_seg for p in alinhar_ao_bruto(palavras, **{**padrao, **dados})]


def test_a_sobra_cresce_a_cada_emenda():
    assert _inicios([5.0, 15.0, 25.0]) == [5.0, 15.02, 25.04]


def test_palavra_na_emenda_pertence_a_parte_que_comeca():
    assert _inicios([9.999, 10.0]) == [9.999, 10.02]


def test_o_fim_da_palavra_anda_junto_com_o_inicio():
    alinhada = alinhar_ao_bruto(
        [Palavra("p", 25.0, 25.2)],
        duracoes=[10.0] * 3,
        duracao_real_seg=30.06,
        audio_offset_ms=0,
    )
    assert alinhada == [Palavra("p", 25.04, 25.24)]


@pytest.mark.parametrize(
    "dados",
    [
        {"duracoes": []},  # bruto anterior ao registro
        {"duracao_real_seg": 0.0},  # duração nunca medida
        {"duracao_real_seg": 45.0},  # registro de outro bruto: não é arredondamento
        {"duracao_real_seg": 29.9},
    ],
)
def test_sem_sobra_de_arredondamento_o_tempo_fica_como_esta(dados):
    assert _inicios([5.0, 25.0], **dados) == [5.0, 25.0]


@pytest.mark.parametrize(("offset", "esperado"), [(250, [5.25, 25.29]), (-250, [4.75, 24.79])])
def test_o_ajuste_de_audio_do_corte_move_a_palavra_com_a_voz(offset, esperado):
    assert _inicios([5.0, 25.0], audio_offset_ms=offset) == esperado


def test_o_ajuste_de_audio_nao_leva_a_palavra_para_antes_do_zero():
    assert _inicios([0.1], audio_offset_ms=-500) == [0.0]
