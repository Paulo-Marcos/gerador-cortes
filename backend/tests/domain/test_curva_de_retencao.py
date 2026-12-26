"""RN-70: a curva de retenção, o normal dela no canal e as marcas, com curvas inventadas."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from app.domain.publicacao.curva_de_retencao import (
    CurvaDoVideo,
    CurvaNormal,
    curva_normal,
    ler_abertura,
    marcar,
)
from app.domain.publicacao.frente_ao_canal import TipoDeVideo, VideoMedido

DIA = date(2026, 10, 1)
SEM_NORMAL = CurvaNormal(pontos=None, base=0, base_desde=None, faltam=20)
# 1000 s: cada ponto vale 10 s, e a abertura (30 s) termina no ponto 3.
DEZESSEIS_MIN = 1000.0


def _curva(pontos, *, dias_antes=0, views=500, seg=DEZESSEIS_MIN, tipo=TipoDeVideo.CORTE):
    video = VideoMedido(tipo, seg, DIA - timedelta(days=dias_antes), views, 40.0)
    return CurvaDoVideo(video, tuple(pontos))


def _descendo(perdas=None, *, ritmo=0.002, comeco=0.8):
    """Perde `ritmo` por ponto; `perdas` troca o quanto se perde ao chegar em cada ponto."""
    pontos, atual = [comeco], comeco
    for i in range(1, 100):
        atual -= (perdas or {}).get(i, ritmo)
        pontos.append(atual)
    return pontos


# ── o normal do canal ────────────────────────────────────────────────────────


def test_o_normal_e_a_mediana_em_cada_ponto():
    baixa, media, alta = [0.2] * 100, [0.5] * 50 + [0.3] * 50, [0.9] * 100
    canal = [_curva(p, dias_antes=d) for d in range(1, 11) for p in (baixa, media, alta)]
    normal = curva_normal(_curva(alta).video, canal)
    assert normal.pontos == tuple(media)
    assert (normal.base, normal.faltam, normal.base_desde) == (30, 0, DIA - timedelta(days=10))


def test_so_entram_parecidos_com_publico_e_anteriores():
    parecidos = [_curva([0.5] * 100, dias_antes=d) for d in range(1, 21)]
    outros = [
        _curva([0.9] * 100, dias_antes=5, seg=300),
        _curva([0.9] * 100, dias_antes=5, seg=40, tipo=TipoDeVideo.SHORT),
        _curva([0.9] * 100, dias_antes=5, views=99),
        _curva([0.9] * 100, dias_antes=0),
    ]
    normal = curva_normal(_curva([0.5] * 100).video, parecidos + outros * 30)
    assert (normal.base, normal.pontos) == (20, (0.5,) * 100)


def test_sem_20_curvas_diz_quantas_faltam():
    canal = [_curva([0.5] * 100, dias_antes=d) for d in range(1, 14)]
    normal = curva_normal(_curva([0.5] * 100).video, canal)
    assert (normal.pontos, normal.base, normal.faltam) == (None, 13, 7)


# ── a abertura ───────────────────────────────────────────────────────────────


def test_a_abertura_diz_quanto_ficou_e_o_normal_no_mesmo_ponto():
    pontos = [1.0, 0.9, 0.8, 0.7, *[0.6] * 96]
    normal = CurvaNormal(tuple([1.0, 0.95, 0.9, 0.85, *[0.5] * 96]), 20, DIA, 0)
    abertura = ler_abertura(_curva(pontos), normal)
    assert (abertura.segundo, abertura.ficaram, abertura.normal) == (30, 0.7, 0.85)
    assert ler_abertura(_curva(pontos), SEM_NORMAL).normal is None


def test_no_short_a_abertura_sao_os_3_primeiros_segundos():
    pontos = [1 - i / 200 for i in range(100)]
    abertura = ler_abertura(_curva(pontos, seg=30, tipo=TipoDeVideo.SHORT), SEM_NORMAL)
    assert (abertura.segundo, abertura.ficaram) == (3, pontos[10])


# ── as quedas ────────────────────────────────────────────────────────────────


def test_a_queda_vira_um_trecho_com_o_tamanho():
    (queda,) = marcar(_curva(_descendo({40: 0.10}))).quedas
    assert (queda.inicio_seg, queda.fim_seg, queda.variacao) == pytest.approx((370, 410, -0.104))


def test_quem_so_perde_no_proprio_ritmo_nao_tem_queda():
    assert marcar(_curva(_descendo(ritmo=0.002))).quedas == ()
    # Perde mais de 3 pontos por trecho no começo, mas é o ritmo deste vídeo.
    rapido = [0.984**i for i in range(100)]
    assert marcar(_curva(rapido, views=5000)).quedas == ()


def test_com_pouco_publico_a_mesma_perda_pode_ser_acaso():
    """Cinco pontos são 5 pessoas em 100, e 250 em 5 mil."""
    pontos = [0.99**i - (0.035 if i >= 50 else 0) for i in range(100)]
    assert marcar(_curva(pontos, views=100)).quedas == ()
    assert len(marcar(_curva(pontos, views=5000)).quedas) == 1

    parado = [0.99 ** min(i, 50) * 0.99 ** max(i - 58, 0) for i in range(100)]
    assert marcar(_curva(parado, views=100)).seguram == ()
    assert len(marcar(_curva(parado, views=5000)).seguram) == 1


def test_oscilacao_pequena_nao_vira_queda():
    assert marcar(_curva(_descendo({40: 0.02, 41: -0.02, 60: 0.022}))).quedas == ()


def test_a_abertura_e_o_fim_do_video_nao_contam_como_queda():
    assert marcar(_curva(_descendo({1: 0.2, 3: 0.2, 95: 0.1, 97: 0.1, 99: 0.1}))).quedas == ()


def test_ficam_as_tres_maiores_sem_repetir_a_mesma_e_na_ordem_do_video():
    quedas = marcar(_curva(_descendo({20: 0.05, 35: 0.12, 50: 0.04, 70: 0.09}))).quedas
    assert [q.inicio_seg for q in quedas] == sorted(q.inicio_seg for q in quedas)
    assert [round(-q.variacao, 2) for q in quedas] == [0.05, 0.12, 0.09]


# ── os trechos que seguram ───────────────────────────────────────────────────


def test_o_trecho_em_que_quase_ninguem_sai_segura():
    parado = dict.fromkeys(range(40, 56), 0.0)
    (trecho,) = marcar(_curva(_descendo(parado, ritmo=0.006))).seguram
    assert trecho.inicio_seg <= 390
    assert trecho.fim_seg >= 560
    assert trecho.variacao >= -0.01


def test_o_trecho_que_o_publico_volta_para_rever_segura_e_a_volta_nao_e_queda():
    pico = {**dict.fromkeys(range(40, 46), -0.02), 46: 0.12}
    marcas = marcar(_curva(_descendo(pico, ritmo=0.006)))
    assert marcas.quedas == ()
    assert any(s.inicio_seg <= 400 and s.fim_seg >= 460 for s in marcas.seguram)


def test_perder_sempre_no_mesmo_ritmo_nao_e_segurar():
    for ritmo in (0.001, 0.002, 0.008):
        assert marcar(_curva(_descendo(ritmo=ritmo))).seguram == ()


def test_video_que_ninguem_larga_segura_inteiro():
    (trecho,) = marcar(_curva([0.7] * 100)).seguram
    assert (trecho.inicio_seg, trecho.fim_seg, trecho.variacao) == (30, 950, 0)


def test_short_minimo_nao_quebra():
    marcas = marcar(_curva(_descendo(), seg=3, tipo=TipoDeVideo.SHORT))
    assert (marcas.quedas, marcas.seguram) == ((), ())
