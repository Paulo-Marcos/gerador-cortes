"""RN-68: a comparação de um vídeo com o canal da época dele, sem banco nem rede."""

from __future__ import annotations

from datetime import date, timedelta

from app.domain.publicacao.frente_ao_canal import (
    TipoDeVideo,
    VideoMedido,
    comparar_retencao,
    comparar_views,
)

DIA = date(2026, 10, 1)


def _video(dias_antes=0, views=100, retencao=40.0, tipo=TipoDeVideo.CORTE, minutos=10.0):
    return VideoMedido(tipo, minutos * 60, DIA - timedelta(days=dias_antes), views, retencao)


def _anteriores(quantos, *, primeiro=1, **campos):
    return [_video(dias_antes=primeiro + i, **campos) for i in range(quantos)]


def test_views_dizem_o_numero_a_mediana_e_quanto_por_cento():
    c = comparar_views(_video(views=120), _anteriores(20, views=100))
    assert (c.valor, c.mediana, c.diferenca, c.faltam) == (120, 100, 20.0, 0)
    assert (c.base, c.base_desde) == (20, DIA - timedelta(days=20))


def test_um_corte_que_estourou_nao_muda_o_normal():
    canal = [*_anteriores(20, views=100), _video(dias_antes=5, views=1_000_000)]
    assert comparar_views(_video(), canal).mediana == 100


def test_so_contam_os_anteriores_e_nunca_o_proprio_nem_os_do_mesmo_dia():
    video = _video(views=999)
    depois = [_video(dias_antes=-d, views=999) for d in range(1, 30)]
    c = comparar_views(video, [video, _video(views=999), *depois, *_anteriores(20)])
    assert (c.base, c.mediana) == (20, 100)


def test_a_referencia_sao_os_90_dias_antes_e_nao_o_historico():
    antigos = _anteriores(200, primeiro=91, views=10)
    c = comparar_views(_video(), [*_anteriores(25, views=100), *antigos])
    assert (c.base, c.mediana) == (25, 100)


def test_epoca_com_poucos_usa_os_20_mais_recentes_e_diz_desde_quando():
    canal = [*_anteriores(5, views=100), *_anteriores(40, primeiro=120, views=10)]
    c = comparar_views(_video(), canal)
    assert (c.base, c.mediana, c.faltam) == (20, 10, 0)
    assert c.base_desde == DIA - timedelta(days=134)


def test_sem_20_em_um_ano_nao_ha_veredito_e_diz_quantos_faltam():
    canal = [*_anteriores(12), *_anteriores(50, primeiro=366)]
    c = comparar_views(_video(), canal)
    assert (c.mediana, c.diferenca, c.base, c.faltam) == (None, None, 12, 8)


def test_shorts_e_cortes_nao_se_misturam():
    canal = [*_anteriores(20, views=100), *_anteriores(20, views=9000, tipo=TipoDeVideo.SHORT)]
    assert comparar_views(_video(), canal).mediana == 100
    assert comparar_views(_video(tipo=TipoDeVideo.SHORT), canal).mediana == 9000


def test_retencao_so_entre_duracoes_parecidas_e_em_pontos():
    canal = [*_anteriores(20, retencao=35.0), *_anteriores(20, retencao=60.0, minutos=4)]
    c = comparar_retencao(_video(retencao=40.0), canal)
    assert c is not None
    assert (c.mediana, c.diferenca) == (35.0, 5.0)


def test_sem_publico_nao_ha_retencao_a_comparar():
    assert comparar_retencao(_video(retencao=None), _anteriores(20)) is None
    c = comparar_retencao(_video(), [*_anteriores(19), _video(dias_antes=3, retencao=None)])
    assert c is not None and c.faltam == 1


def test_mediana_zero_nao_vira_porcentagem():
    c = comparar_views(_video(views=10), _anteriores(20, views=0))
    assert (c.mediana, c.diferenca) == (0, None)
