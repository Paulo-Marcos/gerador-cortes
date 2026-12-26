"""RN-68: o dia em que a base estendida corta costuma ter vários vídeos (shorts em lote)."""

from __future__ import annotations

from datetime import date, timedelta

from app.domain.publicacao.frente_ao_canal import (
    TipoDeVideo,
    VideoMedido,
    comparar_retencao,
    comparar_views,
)

DIA = date(2026, 10, 1)


def _short(dias_antes: int, views: int) -> VideoMedido:
    return VideoMedido(TipoDeVideo.SHORT, 40, DIA - timedelta(days=dias_antes), views, views / 20)


# Três dias iguais, de 12 shorts cada: o 20º cai no meio do segundo dia.
CANAL = [_short(dias, views) for dias in (100, 110, 120) for views in range(100, 1300, 100)]


def test_o_dia_do_corte_entra_inteiro_e_o_normal_nao_sobe_pelo_desempate():
    for canal in (CANAL, CANAL[::-1]):
        c = comparar_views(_short(0, 650), canal)
        assert (c.mediana, c.diferenca, c.base) == (650, 0, 24)
        assert c.base_desde == DIA - timedelta(days=110)


def test_na_retencao_vale_o_mesmo():
    c = comparar_retencao(_short(0, 650), CANAL)
    assert c is not None
    assert (c.mediana, c.diferenca, c.base) == (32.5, 0, 24)
