"""RN-70: o que sobra do trecho que segura depois de cortado pelas quedas."""

from __future__ import annotations

from datetime import date

import pytest
from app.domain.publicacao.curva_de_retencao import CurvaDoVideo, Marcas, marcar
from app.domain.publicacao.frente_ao_canal import TipoDeVideo, VideoMedido


def _quase_parada(quedas: dict[int, float]) -> Marcas:
    """1000 s em que quase ninguém sai, menos nos pontos de `quedas`."""
    pontos, atual = [0.95], 0.95
    for i in range(1, 100):
        atual -= quedas.get(i, 0.0005 if i < 95 else 0.02)
        pontos.append(atual)
    video = VideoMedido(TipoDeVideo.CORTE, 1000.0, date(2026, 10, 1), 5000, 40.0)
    return marcar(CurvaDoVideo(video, tuple(pontos)))


def _horarios(marcas):
    return [(m.inicio_seg, m.fim_seg) for m in marcas]


@pytest.mark.parametrize(
    ("segunda", "entre_as_quedas"),
    [(47, []), (49, []), (50, [(410, 470)])],
    ids=["2 passos", "4 passos", "5 passos"],
)
def test_a_sobra_entre_duas_quedas_so_vira_marca_com_5_passos(segunda, entre_as_quedas):
    marcas = _quase_parada({40: 0.08, segunda: 0.08})
    primeira, ultima = _horarios(marcas.quedas)
    antes, *meio, depois = _horarios(marcas.seguram)
    assert (antes[1], depois[0]) == (primeira[0], ultima[1])
    assert meio == entre_as_quedas


def test_a_queda_que_nao_entra_nas_tres_maiores_tambem_encerra_o_trecho():
    marcas = _quase_parada({20: 0.1, 40: 0.1, 60: 0.1, 80: 0.05})
    assert [round(-q.variacao, 1) for q in marcas.quedas] == [0.1, 0.1, 0.1]
    assert all(s.fim_seg <= 770 or s.inicio_seg >= 810 for s in marcas.seguram)


def test_o_trecho_que_some_no_corte_da_lugar_ao_seguinte():
    """Entre 170 e 210 s sobra pouco: a vaga fica com o trecho do fim do vídeo."""
    marcas = _quase_parada({12: 0.1, 16: 0.1, 24: 0.1, 88: 0.1})
    assert _horarios(marcas.seguram) == [(30, 110), (250, 850), (890, 950)]
