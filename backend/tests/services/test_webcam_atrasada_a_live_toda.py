"""RN-56: a live com a webcam atrasada do começo ao fim não se corrige, mas a tela avisa.

A medida e o banco são os da RN-64; o vídeo montado de verdade está em
`tests/routers/test_webcam_atrasada_no_video_montado`.
"""

# O parâmetro que pede a fixture tem o nome dela.
# ruff: noqa: F401, F811

import json

import pytest
from app.domain.passagem.montagem import ItemDaMontagem
from app.domain.passagem.video_montado import VideoMontado
from app.domain.projeto.trecho_da_live import recortar_medida, sabe_o_atraso
from app.infrastructure.render.bruto_pipeline import RemendoDaWebcam
from app.models import Corte, Projeto
from app.services import sincronia_por_parte as da_tela
from app.services.bruto_defasado import sincronia_ficou_para_tras

from tests.services.test_sincronia_do_bruto_d1330 import WEBCAM, _medida
from tests.services.test_sincronia_por_parte_rn64 import _bruto, _corte, _parte, banco


def _da_live(atraso_ms, *, conclusiva=True):
    medida = _medida(conclusiva=conclusiva)
    medida["camadas"]["webcam"] |= {"degraus": [], "atraso_normal_ms": atraso_ms}
    return medida


async def _ler_com(banco, medida):
    async with banco() as db, db.begin():
        (await db.get_one(Projeto, "p1")).sincronia_da_live = json.dumps(medida)
    return (await da_tela.obter_sincronia_do_corte("c1"))["webcam_atrasada"]


@pytest.mark.asyncio
async def test_o_corte_comum_diz_quanto_a_webcam_parece_atrasada(banco):
    assert await _ler_com(banco, _da_live(700)) == [
        {"inicio_seg": 5500.0, "fim_seg": 5700.0, "atraso_ms": 700}
    ]
    (adiantada,) = await _ler_com(banco, _da_live(-400))
    assert adiantada["atraso_ms"] == -400


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "medida",
    [_da_live(133), _da_live(200), _da_live(None), _da_live(700, conclusiva=False), _medida()],
    ids=["vies", "no-teto-do-vies", "sem-numero", "sem-sinal", "medida-antiga"],
)
async def test_sem_atraso_de_verdade_nao_avisa(banco, medida):
    assert await _ler_com(banco, medida) == []


@pytest.mark.asyncio
async def test_no_video_montado_cada_passagem_tem_o_seu_atraso_e_o_corte_so_ve_o_dele(banco):
    def item(id_, atraso_ms):
        sincronia = recortar_medida(_da_live(atraso_ms), 0.0, 100.0)
        return ItemDaMontagem(id_, "v" * 11, "u", "Live", "", 0.0, 100.0, "", sincronia=sincronia)

    montado = VideoMontado("t", "Tema", [item("a", 700), item("b", 100), item("c", 400)])
    async with banco() as db, db.begin():
        projeto = await db.get_one(Projeto, "p1")
        projeto.montagem, projeto.sincronia_da_live = montado.para_json(), None
        projeto.duracao_segundos = 300
        corte = await db.get_one(Corte, "c1")
        corte.inicio_seg, corte.fim_seg = 50.0, 250.0
    assert (await da_tela.obter_sincronia_do_corte("c1"))["webcam_atrasada"] == [
        {"inicio_seg": 50.0, "fim_seg": 100.0, "atraso_ms": 700},
        {"inicio_seg": 200.0, "fim_seg": 250.0, "atraso_ms": 400},
    ]


def test_a_passagem_leva_o_atraso_da_live_e_nao_entra_como_sem_medida():
    recorte = recortar_medida(_da_live(700), 10.0, 20.0)
    assert recorte == {"caixa": list(WEBCAM), "degraus": [], "atraso_da_live_ms": 700}
    # São avisos diferentes: "não deu para medir" e "mediu, e está atrasada".
    assert sabe_o_atraso(recorte)


def test_deixar_como_esta_nao_pede_bruto_novo(tmp_path):
    bruto = _bruto(tmp_path, _corte())
    dispensado = _corte([_parte(100.0, 200.0, 0, "webcam")])
    assert sincronia_ficou_para_tras(dispensado, bruto) is False
    assert sincronia_ficou_para_tras(_corte([_parte(100.0, 200.0, 700, "webcam")]), bruto) is True
    # Nem o bruto que já saiu com a dispensa no corte.
    assert sincronia_ficou_para_tras(dispensado, _bruto(tmp_path, dispensado)) is False


def test_a_parte_zerada_pede_bruto_novo_quando_muda_a_imagem(tmp_path):
    zerada = [_parte(100.0, 200.0, 0, "webcam")]
    corrigido = _bruto(tmp_path, _corte(), RemendoDaWebcam(WEBCAM, (733,)))
    assert sincronia_ficou_para_tras(_corte(zerada), corrigido) is True
    com_ajuste = _bruto(tmp_path, _corte(ajuste=40))
    assert sincronia_ficou_para_tras(_corte(zerada, ajuste=40), com_ajuste) is True
    com_parte = _bruto(tmp_path, _corte([_parte(100.0, 200.0, 700, "webcam")]))
    assert sincronia_ficou_para_tras(_corte(zerada), com_parte) is True
