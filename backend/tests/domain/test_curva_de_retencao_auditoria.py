"""RN-70: casos que a primeira auditoria do #716 achou, com curvas inventadas."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from app.domain.publicacao.curva_de_retencao import (
    CurvaDoVideo,
    curva_normal,
    ler_abertura,
    marcar,
)
from app.domain.publicacao.frente_ao_canal import TipoDeVideo, VideoMedido

DIA = date(2026, 10, 1)


def _curva(pontos, *, seg=1000.0, dias_antes=0, views=5000, tipo=TipoDeVideo.CORTE):
    video = VideoMedido(tipo, seg, DIA - timedelta(days=dias_antes), views, 40.0)
    return CurvaDoVideo(video, tuple(pontos))


def _perdendo_por_segundo(seg, **resto):
    return _curva([0.98 ** ((i + 0.5) * seg / 100) for i in range(100)], seg=seg, **resto)


def _com_perdas(perdas, *, ritmo=0.002, comeco=0.9):
    pontos, atual = [comeco], comeco
    for i in range(1, 100):
        atual -= perdas.get(i, ritmo)
        pontos.append(atual)
    return pontos


@pytest.mark.parametrize(
    ("tipo", "seg", "base_seg"),
    [(TipoDeVideo.SHORT, 20, 150), (TipoDeVideo.SHORT, 150, 20), (TipoDeVideo.CORTE, 190, 290)],
)
def test_o_normal_da_abertura_e_no_mesmo_segundo_e_nao_no_mesmo_pedaco(tipo, seg, base_seg):
    """Todos perdem o mesmo por segundo: a duração sozinha não pode criar diferença."""
    video = _perdendo_por_segundo(seg, tipo=tipo)
    canal = [_perdendo_por_segundo(base_seg, tipo=tipo, dias_antes=d) for d in range(1, 21)]
    abertura = ler_abertura(video, curva_normal(video.video, canal))
    assert abertura.normal == pytest.approx(abertura.ficaram, abs=0.03)


def test_a_queda_longa_e_uma_so_com_o_tamanho_inteiro_e_nao_esconde_a_outra():
    longa = dict.fromkeys(range(40, 49), 0.03)
    grande, pequena = marcar(_curva(_com_perdas({**longa, 80: 0.05}))).quedas
    assert grande.variacao == pytest.approx(-0.27, abs=0.005)
    assert (grande.inicio_seg, grande.fim_seg) == (390, 490)
    assert pequena.variacao == pytest.approx(-0.05, abs=0.006)


def test_as_marcas_nao_repetem_o_mesmo_minuto():
    perdas = {**dict.fromkeys(range(20, 30), 0.03), 50: 0.06, 52: 0.06, 70: 0.05}
    marcas = marcar(_curva(_com_perdas(perdas, ritmo=0.001)))
    for lista in (marcas.quedas, marcas.seguram):
        assert all(a.fim_seg <= b.inicio_seg for a, b in zip(lista, lista[1:], strict=False))


@pytest.mark.parametrize("fim", [0.0, 0.01])
def test_quem_perde_todo_o_publico_continua_com_as_quedas(fim):
    pontos = [0.8 if i < 30 else 0.5 if i < 60 else 0.2 if i < 90 else fim for i in range(100)]
    quedas = marcar(_curva(pontos, views=500)).quedas
    assert [q.variacao for q in quedas[:2]] == pytest.approx([-0.3, -0.3])


def test_a_queda_precisa_do_dobro_do_ritmo_mesmo_com_muito_publico():
    """Com 100 mil pessoas o acaso é quase nada; quem barra é o ritmo do vídeo."""

    def degrau(extra):
        return [0.99**i - (extra if i >= 20 else 0) for i in range(100)]

    assert marcar(_curva(degrau(0.012), views=100_000)).quedas == ()
    assert len(marcar(_curva(degrau(0.04), views=100_000)).quedas) == 1


def test_perder_exatamente_1_ponto_ainda_segura():
    parado = [0.6 if i < 50 else 0.59 for i in range(30, 70)]
    antes = [0.6 + (30 - i) * 0.012 for i in range(30)]
    depois = [0.59 - (i - 69) * 0.012 for i in range(70, 100)]
    (trecho,) = marcar(_curva(antes + parado + depois)).seguram
    assert (trecho.inicio_seg, trecho.fim_seg) == (300, 700)
