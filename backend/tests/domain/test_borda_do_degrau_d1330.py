"""D-1330: onde a camada muda de atraso, e o atraso de quem nunca esteve certo.

O bloco que acha o degrau tem 12 minutos, e a borda tirada do meio entre dois blocos
erra alguns minutos. O bruto agora CORRIGE com essa borda: minutos a mais seriam uma
webcam certa entortada em 0,7 s.
"""

import random

import pytest
from app.domain.projeto.sincronia_da_live import (
    LAG_MAX_QUADROS,
    JanelaMedida,
    achar_degraus,
    medir_atraso_normal,
    passa_do_vies,
)

MINUTO = 60.0


def _curva(rng, lag):
    return tuple(
        (0.25 * 2.718 ** (-(((k - lag) / 2) ** 2)) if lag is not None else 0.0) + rng.gauss(0, 0.04)
        for k in range(-LAG_MAX_QUADROS, LAG_MAX_QUADROS + 1)
    )


def _janelas(lags, seed):
    rng = random.Random(seed)
    return [JanelaMedida(i * MINUTO, _curva(rng, lag)) for i, lag in enumerate(lags)]


@pytest.mark.parametrize("seed", range(5))
@pytest.mark.parametrize("troca", [61, 62, 63, 64, 65, 66])
def test_a_borda_cai_na_janela_em_que_a_camada_mudou(troca, seed):
    # Seis posições da troca dentro do passo dos blocos: pelo meio entre blocos, a
    # borda ficava parada enquanto a troca andava.
    degraus = achar_degraus(_janelas([-3] * troca + [-25] * (150 - troca), seed))
    assert len(degraus) == 1
    assert abs(degraus[0].inicio_seg - troca * MINUTO) <= MINUTO


def test_silencio_na_virada_deixa_a_borda_dentro_do_silencio():
    # O caso medido: o apresentador ouve a entrevista calado enquanto a câmera volta.
    lags = [-3] * 40 + [-25] * 40 + [None] * 7 + [-3] * 60
    degraus = achar_degraus(_janelas(lags, 3))
    assert len(degraus) == 1
    assert 79 * MINUTO <= degraus[0].fim_seg <= 88 * MINUTO


def test_o_atraso_normal_diz_o_que_a_camada_atrasada_a_live_toda_tem():
    # -25 quadros = a voz chega 833 ms antes da boca = imagem 833 ms atrasada.
    assert abs(medir_atraso_normal(_janelas([-25] * 150, 1)) - 833) <= 34
    assert abs(medir_atraso_normal(_janelas([-3] * 150, 1)) - 100) <= 34
    assert medir_atraso_normal(_janelas([None] * 60, 1)) is None


def test_so_o_que_passa_do_vies_do_metodo_e_atraso_de_verdade():
    assert passa_do_vies(833) and passa_do_vies(-233)
    assert not passa_do_vies(200) and not passa_do_vies(-133) and not passa_do_vies(None)


@pytest.mark.parametrize("seed", range(5))
@pytest.mark.parametrize("minutos_sem_rosto", [4, 8, 10, 12, 15, 40])
def test_camera_que_some_na_virada_deixa_a_borda_no_sumico(minutos_sem_rosto, seed):
    # Sem rosto não há janela: some da lista, em vez de vir com a curva vazia. A busca
    # por tempo ficava sem candidata nenhuma, e a medição da live inteira se perdia.
    antes, depois = 50, 60
    lags = [-3] * antes + [None] * minutos_sem_rosto + [-25] * depois
    janelas = _janelas(lags, seed)
    del janelas[antes : antes + minutos_sem_rosto]
    degraus = achar_degraus(janelas)
    assert len(degraus) == 1
    assert (antes - 1) * MINUTO <= degraus[0].inicio_seg
    assert degraus[0].inicio_seg <= (antes + minutos_sem_rosto + 1) * MINUTO
