"""Onde a janela da câmera para ao acompanhar o rosto (RN-62), só a conta."""

import pytest
from app.domain.short.arranjo_short import de_chave, montar_modelo
from app.domain.short.enquadramento_rosto import RostoDetectado, decidir_ponto_fixo
from app.domain.short.palco_short import montar_plano
from app.domain.short.rosto_no_recorte import (
    EstadoDoRosto,
    LeituraDaCamera,
    explicar_impedimento,
    posicionar,
)

CAMERA = {"x": 40, "y": 140, "w": 1840, "h": 814}
TELA = {"x": 0, "y": 0, "w": 1600, "h": 900}


def _plano(arranjo: str = "pessoa_em_janela", pessoa: dict | None = None):
    regioes = {"pessoa": pessoa or CAMERA, "tela": TELA}
    return montar_plano(montar_modelo(de_chave(arranjo), regioes), regioes)


def _posicionar(centro_x: float | None, livre=(0.0, 1.0), arranjo: str = "pessoa_em_janela"):
    plano, rosto = posicionar(_plano(arranjo), LeituraDaCamera(centro_x, "motivo", livre))
    recorte = next(r for r in plano.recortes if r.regiao == "pessoa")
    return recorte, rosto


def _rosto_na_janela(recorte, centro_x: float) -> float:
    """Onde o rosto cai na janela: 0 é a borda esquerda, 1 a direita."""
    return (centro_x * recorte.escala[0] - recorte.desloca[0]) / recorte.slot.w


@pytest.mark.parametrize("arranjo", ["pessoa_em_janela", "cheia", "dividida_empilhada"])
@pytest.mark.parametrize("centro_x", [0.35, 0.62])
def test_o_rosto_fica_no_meio_da_janela(arranjo, centro_x):
    recorte, rosto = _posicionar(centro_x, arranjo=arranjo)

    assert _rosto_na_janela(recorte, centro_x) == pytest.approx(0.5, abs=0.002)
    assert rosto.estado == EstadoDoRosto.NO_ROSTO


@pytest.mark.parametrize("centro_x", [0.02, 0.98])
def test_perto_da_borda_a_janela_para_no_limite_da_camera(centro_x):
    recorte, rosto = _posicionar(centro_x)
    dx, _ = recorte.desloca

    assert dx == (0 if centro_x < 0.5 else (recorte.escala[0] - recorte.slot.w) // 2 * 2)
    assert rosto.estado == EstadoDoRosto.NO_LIMITE
    assert "limite" in rosto.motivo


def test_a_janela_para_antes_da_faixa_que_veio_no_recorte():
    largura = _plano().recortes[0].escala[0]

    esquerda, rosto = _posicionar(0.05, livre=(0.1, 0.9))
    direita, _ = _posicionar(0.95, livre=(0.1, 0.9))

    assert esquerda.desloca[0] >= 0.1 * largura
    assert direita.desloca[0] + direita.slot.w <= 0.9 * largura
    assert rosto.estado == EstadoDoRosto.NO_LIMITE


def test_faixa_larga_demais_devolve_o_centro_de_hoje():
    recorte, rosto = _posicionar(0.3, livre=(0.3, 0.7))

    assert recorte.desloca == _plano().recortes[0].desloca
    assert rosto.estado == EstadoDoRosto.NO_CENTRO


def test_sem_rosto_vale_o_centro_de_hoje_e_o_motivo_aparece():
    recorte, rosto = _posicionar(None)

    assert recorte == _plano().recortes[0]
    assert rosto.estado == EstadoDoRosto.NO_CENTRO
    assert "motivo" in rosto.motivo


def test_a_tela_compartilhada_nao_se_mexe():
    novo, _ = posicionar(_plano("dividida_empilhada"), LeituraDaCamera(0.2, "m"))

    assert novo.recortes[0] == _plano("dividida_empilhada").recortes[0]


@pytest.mark.parametrize("centro_x", [0.1, 0.333, 0.5, 0.777])
def test_a_previa_e_o_filtro_leem_o_mesmo_deslocamento_par(centro_x):
    recorte, _ = _posicionar(centro_x)
    _, _, x, y = recorte.corte_interno

    assert recorte.desenho["destino"]["x"] == recorte.slot.x - x
    assert recorte.desenho["destino"]["y"] == recorte.slot.y - y
    assert x % 2 == 0


def test_janela_sem_folga_e_arranjo_sem_camera_dizem_por_que_nao_andam():
    regioes = {"tela": TELA}
    so_tela = montar_plano(montar_modelo(de_chave("cheia", "tela"), regioes), regioes)
    quadrada = _plano(pessoa={"x": 0, "y": 0, "w": 800, "h": 800})

    assert "não mostra a câmera" in explicar_impedimento(so_tela)
    assert "não há para onde andar" in explicar_impedimento(quadrada)
    assert explicar_impedimento(_plano()) == ""


# ── De que rosto se trata ───────────────────────────────────────────────────


def _rostos(*pares: tuple[float, float]) -> list[RostoDetectado]:
    return [RostoDetectado(centro_x=x, largura=lado) for x, lado in pares]


def test_com_dois_rostos_no_quadro_vale_o_maior():
    assert decidir_ponto_fixo([_rostos((0.2, 0.1), (0.7, 0.3))] * 12).foco_x == 0.7


def test_rosto_que_troca_de_lado_e_incerto_e_nao_vira_o_meio_vazio():
    veredito = decidir_ponto_fixo([_rostos((0.2, 0.3))] * 6 + [_rostos((0.8, 0.3))] * 6)

    assert veredito.foco_x is None
    assert veredito.motivo == "o rosto muda de lado no trecho"


def test_rosto_em_poucos_quadros_e_incerto():
    assert decidir_ponto_fixo([_rostos((0.2, 0.3))] * 2 + [[]] * 10).foco_x is None


def test_um_falso_positivo_nao_tira_o_ponto_do_rosto():
    quadros = [_rostos((0.3, 0.3))] * 9 + [_rostos((0.9, 0.3))] * 3

    assert decidir_ponto_fixo(quadros).foco_x == 0.3
