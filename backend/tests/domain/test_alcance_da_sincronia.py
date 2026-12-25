"""O alcance da busca da sincronia: até onde vai, e o que sai do que passa dela (D-1323)."""

import math
import random
from dataclasses import replace

import pytest
from app.domain.projeto.sincronia_da_live import (
    FPS,
    METODO_ATUAL,
    METODO_DENSO,
    JanelaMedida,
    MetodoDaMedida,
    achar_degraus,
    deu_para_medir,
    medir_atraso_normal,
)

MINUTO = 60.0


def _janela(minuto: int, atraso_ms: float, alcance: int, largura: float = 2) -> JanelaMedida:
    """Uma curva com o pico no atraso, mesmo que fora da busca. `largura` em quadros."""
    pico = -atraso_ms * FPS / 1000
    curva = tuple(
        math.exp(-(((k - pico) / largura) ** 2)) + 0.02 * math.sin(k * 1.7 + minuto)
        for k in range(-alcance, alcance + 1)
    )
    return JanelaMedida(minuto * MINUTO, curva)


def _live(atraso_ms: float, alcance: int = 45, largura: float = 2) -> list[JanelaMedida]:
    """Duas horas de live, com a camada fora do lugar dos 40 aos 70 minutos."""
    return [_janela(m, atraso_ms if 40 <= m < 70 else 0, alcance, largura) for m in range(1, 120)]


@pytest.mark.parametrize("atraso_ms", [1533, 1600, 1667, 1733, -1533, -1600, -1667, -1733])
def test_atraso_pouco_alem_da_busca_e_corrigido_pelo_valor_da_borda(atraso_ms):
    """Medido: sobram até 233 ms. Descartar o bloco deixaria o atraso inteiro no vídeo."""
    [degrau] = achar_degraus(_live(atraso_ms, largura=4))

    assert degrau.atraso_ms == math.copysign(1500, atraso_ms)
    # Só a encosta do pico cabe na busca: a virada sai menos precisa.
    assert abs(degrau.inicio_seg - 40 * MINUTO) <= 2 * MINUTO
    assert abs(degrau.fim_seg - 70 * MINUTO) <= 2 * MINUTO


@pytest.mark.parametrize("sentido", [1, -1])
def test_o_trecho_alem_da_busca_nao_herda_a_correcao_do_vizinho(sentido):
    """0, 700 e 1600 ms: sem o bloco da borda, o de 700 se esticava até o fim da live."""

    def atraso(minuto: int) -> int:
        return sentido * (0 if minuto < 40 else 700 if minuto < 70 else 1600)

    medio, grande = achar_degraus([_janela(m, atraso(m), 45) for m in range(1, 120)])

    assert (medio.atraso_ms, grande.atraso_ms) == (sentido * 700, sentido * 1500)
    assert abs(medio.fim_seg - 70 * MINUTO) <= MINUTO
    assert grande.inicio_seg == medio.fim_seg


def test_a_forca_minima_vale_para_toda_a_leitura_da_camada():
    live = _live(0)
    assert deu_para_medir(live)
    assert abs(medir_atraso_normal(live)) <= 1000 / FPS

    assert not deu_para_medir(live, math.inf)
    assert medir_atraso_normal(live, math.inf) is None


def test_busca_maior_mede_o_atraso_grande_na_mesma_convencao():
    [degrau] = achar_degraus(_live(2500, alcance=90))
    assert abs(degrau.atraso_ms - 2500) <= 1000 / FPS
    assert abs(degrau.inicio_seg - 40 * MINUTO) <= MINUTO
    assert abs(degrau.fim_seg - 70 * MINUTO) <= MINUTO


def _live_com_ruido(
    metodo: MetodoDaMedida,
    semente: int,
    atraso_ms: float = 0,
    minutos: int = 0,
    altura: float = 0.2,
) -> list[JanelaMedida]:
    """Duas horas com ruído forte, medidas do jeito do método; o desvio começa aos 45 min."""
    acaso = random.Random(semente)
    janelas = []
    for i in range(1, int(7180 / metodo.espaco_seg)):
        inicio = i * metodo.espaco_seg
        fora = 45 * MINUTO <= inicio < (45 + minutos) * MINUTO
        pico = -(atraso_ms if fora else 0) * FPS / 1000
        curva = tuple(
            altura * math.exp(-(((k - pico) / 1.5) ** 2)) + acaso.gauss(0, 0.1)
            for k in range(-metodo.lag_max, metodo.lag_max + 1)
        )
        janelas.append(JanelaMedida(inicio, curva))
    return janelas


def _degraus(metodo: MetodoDaMedida, *live) -> list:
    return achar_degraus(_live_com_ruido(metodo, *live), metodo.confianca_minima)


def test_o_metodo_denso_acha_o_desvio_curto_e_grande_que_o_atual_perde():
    achados = [_degraus(METODO_DENSO, semente, 2000, 8) for semente in range(10)]

    assert sum(len(d) == 1 and abs(d[0].atraso_ms - 2000) <= 50 for d in achados) >= 8
    assert not any(_degraus(METODO_ATUAL, semente, 2000, 8) for semente in range(10))


def _falsos_alarmes(metodo: MetodoDaMedida) -> int:
    """Em 40 lives certas, de sinal fraco, quantas saem com algum degrau."""
    return sum(bool(_degraus(metodo, semente, 0, 0, 0.1)) for semente in range(40))


def test_a_forca_exigida_no_metodo_denso_segura_o_falso_alarme():
    sem_a_exigencia = replace(METODO_DENSO, confianca_minima=METODO_ATUAL.confianca_minima)

    assert _falsos_alarmes(METODO_DENSO) <= _falsos_alarmes(METODO_ATUAL)
    assert _falsos_alarmes(sem_a_exigencia) > _falsos_alarmes(METODO_ATUAL)
