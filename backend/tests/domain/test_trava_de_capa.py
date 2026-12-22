"""RN-51: a decisão pura da trava de capa (#566)."""

import pytest
from app.domain.compartilhado.erros import PedidoInvalido
from app.domain.publicacao.trava_de_capa import SemCapa, exigir_capa

TRAVADOS = ["youtube", "youtube_shorts", "tiktok", "tiktok_horizontal"]


@pytest.mark.parametrize("destino", TRAVADOS)
def test_sem_capa_bloqueia(destino):
    with pytest.raises(SemCapa, match="Publicar sem capa"):
        exigir_capa(destino, tem_capa=False, forcado=False)


@pytest.mark.parametrize("destino", TRAVADOS)
def test_com_capa_passa_e_nao_conta_como_forcado(destino):
    assert exigir_capa(destino, tem_capa=True, forcado=False) is False
    assert exigir_capa(destino, tem_capa=True, forcado=True) is False


@pytest.mark.parametrize("destino", TRAVADOS)
def test_forcado_passa_e_diz_que_foi_forcado(destino):
    assert exigir_capa(destino, tem_capa=False, forcado=True) is True


def test_instagram_segue_como_hoje():
    assert exigir_capa("instagram_reels", tem_capa=False, forcado=False) is False


def test_a_recusa_e_pedido_invalido_e_tem_codigo_proprio():
    """O status vem do tratador global; o código é o que a tela reconhece."""
    assert issubclass(SemCapa, PedidoInvalido)
    assert SemCapa.codigo == "sem_capa"


def test_no_tiktok_o_corte_e_informado_de_que_falta_a_capa_vertical():
    """Ele pode ter a do YouTube, que não serve lá."""
    with pytest.raises(SemCapa, match="capa vertical do TikTok"):
        exigir_capa("tiktok_horizontal", tem_capa=False, forcado=False)
