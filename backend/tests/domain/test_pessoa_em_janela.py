"""O arranjo "Pessoa em janela": o apresentador afastado, sem a faixa da live.

Em tela cheia o recorte da câmera cobre 1080x1920, e o tamanho do rosto depende
só da altura dele: abrir o recorte traz as faixas da live, fechar aproxima o
rosto. Com a janela mais baixa o recorte pode parar na borda da câmera e o rosto
ainda diminui. As medidas são as da live da D-957.
"""

from __future__ import annotations

import pytest
from app.domain.short.arranjo_short import Arranjo, catalogo, de_chave, montar_modelo, sugerir
from app.domain.short.palco_short import CANVAS, montar_plano

CHAVE = "pessoa_em_janela"
QUADRO_TODO = {"x": 0, "y": 0, "w": 1920, "h": 1080}
SO_A_CAMERA = {"x": 40, "y": 140, "w": 1840, "h": 814}
TELA = {"x": 365, "y": 180, "w": 1325, "h": 720}


def _recorte(arranjo: Arranjo, pessoa: dict, ajustes: dict | None = None):
    regioes = {"pessoa": pessoa, "tela": TELA}
    (recorte,) = montar_plano(montar_modelo(arranjo, regioes), regioes, ajustes).recortes
    return recorte


def _ampliacao(arranjo: Arranjo, pessoa: dict) -> float:
    return _recorte(arranjo, pessoa).escala[1] / pessoa["h"]


def test_a_chave_vai_e_volta():
    assert de_chave(CHAVE).chave == CHAVE


def test_a_pessoa_fica_numa_janela_com_fundo_em_cima_e_embaixo():
    janela = _recorte(de_chave(CHAVE), SO_A_CAMERA).janela

    assert janela["w"] == CANVAS.largura
    assert janela["y"] > 0
    assert janela["y"] + janela["h"] < CANVAS.altura


def test_o_rosto_fica_menor_que_na_tela_cheia_mesmo_sem_as_faixas():
    """Menor até que a tela cheia com o recorte aberto, que trazia as faixas."""
    em_janela = _ampliacao(de_chave(CHAVE), SO_A_CAMERA)

    assert em_janela < _ampliacao(Arranjo(), SO_A_CAMERA)
    assert em_janela < _ampliacao(Arranjo(), QUADRO_TODO)


def test_o_recorte_da_fonte_e_o_que_o_operador_marcou():
    """O arranjo muda onde a janela cai, nunca o retângulo marcado na live."""
    assert _recorte(de_chave(CHAVE), SO_A_CAMERA).desenho["origem"] == SO_A_CAMERA


def test_o_tamanho_ajustado_a_mao_vence_o_do_arranjo():
    ajuste = {"x": 100, "y": 500, "w": 880, "h": 700}

    assert _recorte(de_chave(CHAVE), SO_A_CAMERA, {"pessoa": ajuste}).janela == ajuste


@pytest.mark.parametrize("regioes", [{}, {"quadro": QUADRO_TODO}, {"tela": TELA}])
def test_sem_a_pessoa_marcada_nao_monta_e_diz_o_que_falta(regioes):
    """O quadro inteiro na janela traria de volta a faixa que ela existe para tirar."""
    item = next(i for i in catalogo(regioes) if i["chave"] == CHAVE)

    assert montar_modelo(de_chave(CHAVE), regioes) is None
    assert (item["possivel"], item["impedimento"]) == (False, "falta marcar: pessoa")


def test_o_catalogo_oferece_com_nome_e_porque():
    item = next(i for i in catalogo({"pessoa": SO_A_CAMERA}) if i["chave"] == CHAVE)

    assert item["nome"] == "Pessoa em janela"
    assert item["porque"]
    assert (item["possivel"], item["janelas"]) == (True, 1)


@pytest.mark.parametrize(
    "regioes", [{"pessoa": SO_A_CAMERA}, {"pessoa": SO_A_CAMERA, "tela": TELA}]
)
def test_ninguem_ganha_a_janela_sem_escolher(regioes):
    """Short que não escolheu arranjo continua com o sugerido de antes."""
    assert sugerir(regioes).chave != CHAVE
    assert de_chave("").chave == "cheia"
