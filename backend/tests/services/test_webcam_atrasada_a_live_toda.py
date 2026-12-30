"""RN-56: a live com a webcam atrasada do começo ao fim não se corrige, mas a tela avisa.

A medida e o banco são os da RN-64; o vídeo montado de verdade está em
`tests/routers/test_webcam_atrasada_no_video_montado`.
"""

# O parâmetro que pede a fixture tem o nome dela.
# ruff: noqa: F401, F811

import json
import random
from math import exp

import pytest
from app.domain.compartilhado.time_convert import seg_to_hms
from app.domain.passagem.montagem import ItemDaMontagem
from app.domain.passagem.video_montado import VideoMontado
from app.domain.projeto.sincronia_da_live import (
    LAG_MAX_QUADROS,
    JanelaMedida,
    medir_atraso_da_live_inteira,
    medir_atraso_normal,
    passa_do_vies,
)
from app.domain.projeto.trecho_da_live import recortar_medida, sabe_o_atraso
from app.infrastructure.render.bruto_pipeline import RemendoDaWebcam
from app.models import Corte, Projeto
from app.services import sincronia_por_parte as da_tela
from app.services.bruto_defasado import sincronia_ficou_para_tras

from tests.services.test_sincronia_do_bruto_d1330 import WEBCAM, Live, _medida
from tests.services.test_sincronia_por_parte_rn64 import _bruto, _corte, _parte, banco


def _da_live(atraso_ms, *, conclusiva=True):
    medida = _medida(conclusiva=conclusiva)
    medida["camadas"]["webcam"] |= {"degraus": [], "atraso_da_live_ms": atraso_ms}
    return medida


async def _ler_com(banco, medida):
    async with banco() as db, db.begin():
        (await db.get_one(Projeto, "p1")).sincronia_da_live = json.dumps(medida)
    return (await da_tela.obter_sincronia_do_corte("c1"))["webcam_atrasada"]


@pytest.mark.asyncio
async def test_o_corte_comum_diz_quanto_a_webcam_parece_atrasada(banco):
    assert await _ler_com(banco, _da_live(700)) == [
        {"inicio_seg": 5500.0, "fim_seg": 5700.0, "atraso_ms": 700, "ja_corrige_ms": 0}
    ]
    (adiantada,) = await _ler_com(banco, _da_live(-400))
    assert adiantada["atraso_ms"] == -400


@pytest.mark.asyncio
@pytest.mark.parametrize("medida", [_da_live(0), _medida()], ids=["em-dia", "medida-antiga"])
async def test_sem_atraso_de_verdade_nao_avisa(banco, medida):
    assert await _ler_com(banco, medida) == []


@pytest.mark.asyncio
async def test_muitos_trechos_com_a_mesma_correcao_sao_uma_parte_so(banco):
    """Uma parte por trecho estouraria as 20 que o corte aceita, e nem dispensar daria."""
    medida = _da_live(700)
    degrau = {"inicio_seg": 5600.0, "fim_seg": 7920.0, "atraso_ms": 300}
    medida["camadas"]["webcam"]["degraus"] = [degrau]
    desvios = [
        {"inicio_hms": seg_to_hms(s), "fim_hms": seg_to_hms(s + 2)} for s in range(5505, 5700, 8)
    ]
    async with banco() as db, db.begin():
        (await db.get_one(Corte, "c1")).desvios = json.dumps(desvios)
    antes, dentro = await _ler_com(banco, medida)
    assert (antes["inicio_seg"], antes["ja_corrige_ms"]) == (5500.0, 0)
    assert (dentro["fim_seg"], dentro["ja_corrige_ms"]) == (5700.0, 300)
    # A correção muda onde o atraso começa, e não na emenda do trecho.
    assert antes["fim_seg"] == dentro["inicio_seg"] == 5600.0


# ─── de onde vem o número ────────────────────────────────────────────────────


def _live(lag, seed, quantas=150):
    """Curvas de correlação: ruído, com um pico em `lag` quando a boca acompanha a voz."""
    rng = random.Random(seed)

    def curva():
        # O ruído de verdade é liso: atrasos vizinhos sobem e descem juntos.
        solto = [rng.gauss(0, 0.04) for _ in range(2 * LAG_MAX_QUADROS + 5)]
        ruido = [sum(solto[i : i + 5]) / 5**0.5 for i in range(2 * LAG_MAX_QUADROS + 1)]
        return tuple(
            r + (0.15 * exp(-(((k - lag) / 2) ** 2)) if lag is not None else 0)
            for k, r in zip(range(-LAG_MAX_QUADROS, LAG_MAX_QUADROS + 1), ruido, strict=True)
        )

    return [JanelaMedida(i * 60.0, curva()) for i in range(quantas)]


def test_ruido_nao_vira_aviso_e_atraso_de_verdade_vira():
    so_ruido = [_live(None, seed) for seed in range(40)]
    # O caso existe: sem o critério, várias destas lives pareceriam atrasadas.
    pareciam = sum(passa_do_vies(medir_atraso_normal(live)) for live in so_ruido)
    avisam = sum(medir_atraso_da_live_inteira(live) != 0 for live in so_ruido)
    assert pareciam >= 10
    assert avisam <= 2
    for seed in range(10):
        assert abs(medir_atraso_da_live_inteira(_live(-21, seed)) - 700) <= 34
        assert medir_atraso_da_live_inteira(_live(-3, seed)) == 0


def test_o_nivel_precisa_da_maioria_e_de_blocos_sem_janela_em_comum():
    # 20 janelas dão três blocos vizinhos, que são quase a mesma evidência.
    assert medir_atraso_normal(_live(-21, 1, quantas=20)) == 700
    assert medir_atraso_da_live_inteira(_live(-21, 1, quantas=20)) == 0
    # Um terço da live em cada atraso: nenhum vale para a live inteira.
    dividida = [
        JanelaMedida(j.inicio_seg + 3600 * i, j.curva)
        for i, lag in enumerate((-12, -21, -33))
        for j in _live(lag, i, quantas=60)
    ]
    assert medir_atraso_da_live_inteira(dividida) == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(("normal_ms", "mede"), [(700, True), (133, False)])
async def test_so_a_medida_antiga_que_parece_atrasada_e_refeita(
    monkeypatch, tmp_path, normal_ms, mede
):
    antiga = _medida()
    antiga["camadas"]["webcam"]["atraso_normal_ms"] = normal_ms
    caso = Live(monkeypatch, tmp_path, antiga)
    await caso.preparar((6000.0, 6020.0))
    assert (caso.janelas > 0) is mede
    # Refeita, ela responde: não se mede outra vez no próximo bruto.
    gravada = json.loads(caso.projeto.sincronia_da_live)["camadas"]["webcam"]
    assert ("atraso_da_live_ms" in gravada) is mede


@pytest.mark.asyncio
async def test_no_video_montado_cada_passagem_tem_o_seu_atraso_e_o_corte_so_ve_o_dele(banco):
    def item(id_, atraso_ms):
        sincronia = recortar_medida(_da_live(atraso_ms), 0.0, 100.0)
        return ItemDaMontagem(id_, "v" * 11, "u", "Live", "", 0.0, 100.0, "", sincronia=sincronia)

    montado = VideoMontado("t", "Tema", [item("a", 700), item("b", 0), item("c", 400)])
    async with banco() as db, db.begin():
        projeto = await db.get_one(Projeto, "p1")
        projeto.montagem, projeto.sincronia_da_live = montado.para_json(), None
        projeto.duracao_segundos = 300
        corte = await db.get_one(Corte, "c1")
        corte.inicio_seg, corte.fim_seg = 50.0, 250.0
    assert (await da_tela.obter_sincronia_do_corte("c1"))["webcam_atrasada"] == [
        {"inicio_seg": 50.0, "fim_seg": 100.0, "atraso_ms": 700, "ja_corrige_ms": 0},
        {"inicio_seg": 200.0, "fim_seg": 250.0, "atraso_ms": 400, "ja_corrige_ms": 0},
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
