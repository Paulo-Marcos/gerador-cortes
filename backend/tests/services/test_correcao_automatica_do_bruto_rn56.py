"""RN-56: a live inteira atrasada e a virada no meio do trecho, do bruto à tela e ao short."""

# O parâmetro que pede a fixture tem o nome dela.
# ruff: noqa: F401, F811

import json

import pytest
from app.domain.short.sincronia_automatica import Situacao, TrechoDoBruto, planejar
from app.infrastructure import trechos_do_bruto
from app.infrastructure.render.bruto_pipeline import RemendoDaWebcam
from app.infrastructure.render.imagem_adiantada import ImagemAdiantada
from app.models import Corte, Projeto
from app.services import sincronia_por_parte as da_tela
from app.services.sincronia_do_bruto import registrar_o_bruto

from tests.services.test_sincronia_do_bruto_d1330 import WEBCAM, _medida
from tests.services.test_sincronia_por_parte_rn64 import _corte, _parte, banco, live

NA_VIRADA = (5500.0, 5600.0)  # o degrau de 733 ms começa aos 5520 s


def _com_a_live_inteira(atraso_ms, degraus=None):
    medida = _medida()
    webcam = medida["camadas"]["webcam"]
    webcam["atraso_da_live_ms"] = atraso_ms
    if degraus is not None:
        webcam["degraus"] = degraus
    return medida


# ─── o remendo ───────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_a_live_inteira_atrasada_sai_corrigida_pelo_valor_cheio(live):
    remendo = await live([], _com_a_live_inteira(700, [])).preparar((600.0, 640.0), (700.0, 720.0))
    assert remendo == RemendoDaWebcam(WEBCAM, (700, 700))


@pytest.mark.asyncio
@pytest.mark.parametrize("atraso_ms", [299, -299, 0])
async def test_pouco_atraso_na_live_inteira_nao_se_corrige(live, atraso_ms):
    assert await live([], _com_a_live_inteira(atraso_ms, [])).preparar((600.0, 640.0)) is None


@pytest.mark.asyncio
async def test_a_parte_e_o_ajuste_do_som_vencem_a_live_inteira(live):
    medida = _com_a_live_inteira(700, [])
    # "Deixar como está" é a parte zerada: o trecho sai como veio.
    recusado = await live([_parte(600.0, 640.0, 0, "webcam")], medida).preparar((600.0, 640.0))
    assert recusado.por_parte == ((),)
    acertado = await live([_parte(600.0, 640.0, 650, "webcam")], medida).preparar((600.0, 640.0))
    assert acertado.por_parte == ((ImagemAdiantada(600.0, 640.0, 650, WEBCAM),),)
    assert await live([], medida, ajuste=-120).preparar((600.0, 640.0)) is None


@pytest.mark.asyncio
async def test_o_atraso_que_comeca_no_meio_do_trecho_vale_dali_em_diante(live):
    remendo = await live([]).preparar(NA_VIRADA, (6000.0, 6020.0))
    assert remendo.por_parte == ((ImagemAdiantada(5520.0, 5600.0, 733, WEBCAM),), None)
    # O trecho que não se divide segue pelo caminho de sempre.
    assert remendo.atrasos_ms[1] == 733


@pytest.mark.asyncio
async def test_a_parte_que_atravessa_a_virada_continua_uma_so(live):
    remendo = await live([_parte(5510.0, 5530.0, 200, "webcam")]).preparar(NA_VIRADA)
    assert remendo.por_parte == (
        (
            ImagemAdiantada(5510.0, 5530.0, 200, WEBCAM),
            ImagemAdiantada(5530.0, 5600.0, 733, WEBCAM),
        ),
    )


# ─── o registro ao lado do bruto ─────────────────────────────────────────────


async def _registrar(tmp_path, caso, *segmentos):
    bruto = tmp_path / "clip_raw.mkv"
    bruto.write_bytes(b"x")
    registrar_o_bruto(caso.corte, bruto, list(segmentos), await caso.preparar(*segmentos))
    return trechos_do_bruto.ler_sincronia(bruto)


@pytest.mark.asyncio
async def test_o_registro_guarda_quanto_andou_em_cada_pedaco(live, tmp_path):
    caso = live([_parte(5540.0, 5550.0, 200, "webcam")], _com_a_live_inteira(400))
    aplicada = await _registrar(tmp_path, caso, NA_VIRADA)
    assert aplicada.webcam == [[5500.0, 5520.0], [5520.0, 5540.0], [5550.0, 5600.0]]
    assert aplicada.webcam_ms == [400, 1133, 1133]


def test_o_registro_de_antes_continua_legivel(tmp_path):
    bruto = tmp_path / "clip_raw.mkv"
    trechos_do_bruto.arquivo_do_registro(bruto).write_text(
        json.dumps({"sincronia": {"partes": [], "webcam": [[1.0, 2.0]]}}), encoding="utf-8"
    )
    aplicada = trechos_do_bruto.ler_sincronia(bruto)
    assert (aplicada.webcam, aplicada.webcam_ms) == ([[1.0, 2.0]], None)


# ─── o short desconta o que o bruto andou de verdade ─────────────────────────


def _short(corrigidos_ms, no_bruto_ms=0):
    return planejar(
        [(10.0, 30.0)],
        [TrechoDoBruto(100.0, 140.0, no_bruto_ms, 700)],
        corrigidos=[(100.0, 140.0)],
        corrigidos_ms=corrigidos_ms,
        do_operador=[],
    )


def test_o_short_nao_corrige_de_novo_a_live_inteira_que_o_bruto_ja_corrigiu():
    assert _short([700]).situacao is Situacao.JA_NO_BRUTO
    # O bruto saiu com outra medida: falta só a diferença.
    assert _short([500]).atraso_ms == 200
    # O bruto de antes não guardava os ms, e só tirava o degrau.
    assert _short(None, no_bruto_ms=0).atraso_ms == 700


# ─── o que a tela lê ─────────────────────────────────────────────────────────


async def _ler(banco, medida, **campos):
    async with banco() as db, db.begin():
        (await db.get_one(Projeto, "p1")).sincronia_da_live = json.dumps(medida)
        corte = await db.get_one(Corte, "c1")
        for nome, valor in campos.items():
            setattr(corte, nome, valor)
    return await da_tela.obter_sincronia_do_corte("c1")


def _pedaco(inicio, fim, ms):
    return {"inicio_seg": inicio, "fim_seg": fim, "atraso_ms": ms}


@pytest.mark.asyncio
async def test_a_tela_sabe_o_que_o_proximo_bruto_corrige(banco):
    lido = await _ler(banco, _com_a_live_inteira(400))
    assert lido["proximo_bruto"] == [_pedaco(5500.0, 5520.0, 400), _pedaco(5520.0, 5700.0, 1133)]
    # Recusar a live inteira mantém só o degrau, a partir da virada.
    assert [(a["fim_seg"], a["ja_corrige_ms"]) for a in lido["webcam_atrasada"]] == [
        (5520.0, 0),
        (5700.0, 733),
    ]
    # "Mudar" parte do que o bruto faz ali, e não só do degrau.
    webcam = next(a for a in lido["automaticas"] if a["camada"] == "webcam")
    assert webcam["atraso_ms"] == 1133


@pytest.mark.asyncio
async def test_pouco_atraso_avisa_e_nao_promete_corrigir(banco):
    lido = await _ler(banco, _com_a_live_inteira(233, []))
    assert lido["proximo_bruto"] == [] and lido["webcam_atrasada"][0]["atraso_ms"] == 233


@pytest.mark.asyncio
async def test_a_tela_sabe_se_o_bruto_do_disco_ja_saiu_corrigido(banco, live, tmp_path):
    medida = _com_a_live_inteira(700, [])
    trecho = (5500.0, 5700.0)
    assert (await _ler(banco, medida, arquivo_clip_path="clip_raw.mkv"))["bruto_corrigido"] is False
    await _registrar(tmp_path, live([], medida), trecho)
    assert (await _ler(banco, medida))["bruto_corrigido"] is True
    assert (await _ler(banco, _com_a_live_inteira(500, [])))["bruto_corrigido"] is False
    # O bruto de antes, que só tirava o degrau: refazê-lo corrige.
    registrar_o_bruto(_corte(), tmp_path / "clip_raw.mkv", [trecho], RemendoDaWebcam(WEBCAM, (0,)))
    assert (await _ler(banco, medida))["bruto_corrigido"] is False


@pytest.mark.asyncio
async def test_o_bruto_que_so_tirou_o_degrau_nao_passa_por_corrigido(banco, tmp_path):
    medida, trecho = _com_a_live_inteira(400), (5520.0, 5700.0)
    (tmp_path / "clip_raw.mkv").write_bytes(b"x")

    async def no_bruto(medida):
        lido = await _ler(banco, medida, arquivo_clip_path="clip_raw.mkv")
        return next(a["no_bruto"] for a in lido["automaticas"] if a["camada"] == "webcam")

    # O registro de antes não tem os ms; o de agora tem.
    for ms in (None, [733]):
        aplicada = trechos_do_bruto.SincroniaAplicada([], [list(trecho)], ms)
        trechos_do_bruto.gravar(tmp_path / "clip_raw.mkv", [trecho], 0, aplicada)
        assert await no_bruto(_com_a_live_inteira(0)) is True
        # Agora são 1133 ms ali, e aquele bruto andou 733: quem corrige é o próximo.
        assert await no_bruto(medida) is False


@pytest.mark.asyncio
async def test_no_video_montado_nada_se_promete(banco):
    from app.domain.passagem.video_montado import ItemDaMontagem, VideoMontado

    item = ItemDaMontagem("a", "v" * 11, "u", "Live", "", 0.0, 100.0, "", sincronia=None)
    montado = VideoMontado("t", "Tema", [item]).para_json()
    async with banco() as db, db.begin():
        (await db.get_one(Projeto, "p1")).montagem = montado
    lido = await _ler(banco, _com_a_live_inteira(700))
    assert lido["proximo_bruto"] == [] and lido["bruto_corrigido"] is False
