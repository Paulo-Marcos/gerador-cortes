"""D-1323: a deriva de sincronia de uma camada da live vira degraus.

As curvas aqui são sintéticas: um pico de correlação no atraso escolhido, mais
ruído. É o mesmo formato que a infraestrutura entrega por janela de 20 s (o
método da D-602), sem depender de vídeo nem de rosto.
"""

import random

from app.domain.projeto.sincronia_da_live import (
    LAG_MAX_QUADROS,
    Degrau,
    JanelaMedida,
    achar_degraus,
    converter_caixa_em_pixels,
    converter_degraus_em_json,
    deu_para_medir,
    ler_degraus,
    listar_instantes_das_janelas,
    obter_atraso_no_instante,
)

ESPACO = 60.0  # uma janela por minuto, como a medição da live do Haddad


def _curva(rng, lag_quadros, altura=0.25, ruido=0.04):
    return tuple(
        (altura * 2.718 ** (-(((k - lag_quadros) / 2) ** 2)) if lag_quadros is not None else 0.0)
        + rng.gauss(0, ruido)
        for k in range(-LAG_MAX_QUADROS, LAG_MAX_QUADROS + 1)
    )


def _janelas(lags, seed=7, **kw):
    rng = random.Random(seed)
    return [JanelaMedida(i * ESPACO, _curva(rng, lag, **kw)) for i, lag in enumerate(lags)]


def test_camada_sempre_no_mesmo_atraso_nao_tem_degrau():
    # -3 quadros é o viés do método numa camada sincronizada: vira a linha de base.
    assert achar_degraus(_janelas([-3] * 150)) == []


def test_camera_que_atrasa_no_meio_da_live_vira_um_degrau():
    # O caso medido na live do Haddad: base -100 ms, um trecho em -833 ms.
    lags = [-3] * 90 + [-25] * 40 + [-3] * 30
    degraus = achar_degraus(_janelas(lags))
    assert len(degraus) == 1
    d = degraus[0]
    # a imagem da camada está 733 ms atrás da voz (±1 quadro)
    assert abs(d.atraso_ms - 733) <= 34
    # a borda cai perto da troca real (90 min e 130 min), com folga de um passo de bloco
    assert abs(d.inicio_seg - 90 * ESPACO) <= 6 * ESPACO
    assert abs(d.fim_seg - 130 * ESPACO) <= 6 * ESPACO


def test_linha_de_base_e_o_nivel_dominante_nao_o_primeiro():
    # A live começa num trecho curto fora e passa a maior parte sincronizada.
    lags = [-20] * 30 + [-3] * 120
    degraus = achar_degraus(_janelas(lags))
    assert len(degraus) == 1
    assert degraus[0].inicio_seg == 0.0
    assert abs(degraus[0].atraso_ms - 567) <= 34


def test_trecho_sem_sinal_nao_inventa_degrau():
    # Janelas sem pico (ninguém falando em quadro) no meio de uma live sincronizada.
    lags = [-3] * 60 + [None] * 40 + [-3] * 60
    assert achar_degraus(_janelas(lags)) == []


def test_um_bloco_isolado_fora_do_nivel_nao_basta():
    # Uma única janela muito forte num atraso estranho: some no empilhamento.
    lags = [-3] * 70 + [30] + [-3] * 70
    assert achar_degraus(_janelas(lags)) == []


def test_salto_menor_que_o_minimo_e_ignorado():
    # 2 quadros (67 ms) abaixo do salto mínimo de 100 ms.
    lags = [-3] * 80 + [-5] * 40 + [-3] * 30
    assert achar_degraus(_janelas(lags)) == []


def test_degrau_com_imagem_adiantada_tem_atraso_negativo():
    lags = [-3] * 90 + [12] * 40 + [-3] * 30
    degraus = achar_degraus(_janelas(lags))
    assert len(degraus) == 1
    assert abs(degraus[0].atraso_ms - (-500)) <= 34


def test_atraso_no_instante_le_o_degrau_e_zero_fora_dele():
    degraus = [Degrau(100.0, 200.0, 733)]
    assert obter_atraso_no_instante(degraus, 50.0) == 0
    assert obter_atraso_no_instante(degraus, 100.0) == 733
    assert obter_atraso_no_instante(degraus, 199.9) == 733
    assert obter_atraso_no_instante(degraus, 200.0) == 0


def test_degraus_vao_e_voltam_do_json():
    degraus = [Degrau(5525.0, 8080.0, 733), Degrau(8080.0, 9500.0, 133)]
    assert ler_degraus(converter_degraus_em_json(degraus)) == degraus


def test_json_ilegivel_e_ausencia_de_degraus():
    assert ler_degraus("") == []
    assert ler_degraus("nao e json") == []
    assert ler_degraus([{"inicio_seg": "x"}]) == []


def test_uma_janela_por_minuto_sem_passar_do_fim():
    assert listar_instantes_das_janelas(200.0) == [60.0, 120.0, 180.0]
    assert listar_instantes_das_janelas(199.0) == [60.0, 120.0]
    assert listar_instantes_das_janelas(50.0) == []


def test_webcam_do_layout_vira_pixels_do_video_720p():
    # crop_facecam do padrão global da PROD, medido no canvas 1920x1080
    crop = {"x": 21, "y": 280, "w": 639, "h": 442}
    assert converter_caixa_em_pixels(crop, 1280, 720) == (14, 186, 426, 294)


def test_caixa_que_sai_do_quadro_e_aparada():
    crop = {"x": 1800, "y": 1000, "w": 400, "h": 400}
    x, y, w, h = converter_caixa_em_pixels(crop, 1280, 720)
    assert x + w <= 1280 and y + h <= 720 and w >= 2 and h >= 2


def test_camera_atrasada_na_maior_parte_da_live_nao_vira_o_normal():
    # "Começa boa e termina ruim": o trecho bom é o menor, e é ele o normal.
    degraus = achar_degraus(_janelas([-3] * 50 + [-25] * 100))
    assert len(degraus) == 1
    assert abs(degraus[0].atraso_ms - 733) <= 34
    assert abs(degraus[0].inicio_seg - 50 * ESPACO) <= 6 * ESPACO


def test_live_atrasada_do_comeco_ao_fim_nao_tem_com_que_comparar():
    assert achar_degraus(_janelas([-25] * 150)) == []


def test_sem_janelas_ou_com_live_curta_nao_ha_degrau_nem_medida():
    for janelas in ([], _janelas([-3] * 11), _janelas([None] * 60)):
        assert achar_degraus(janelas) == []
        assert not deu_para_medir(janelas)
    assert deu_para_medir(_janelas([-3] * 60))
