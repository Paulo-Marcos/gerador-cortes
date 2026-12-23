"""A conferência só usa a legenda que está queimada no arquivo em disco (RN-56)."""

import json
import os

import pytest
from app.infrastructure import legenda_do_render

_CAPTIONS = [{"text": "oi", "startMs": 0, "endMs": 300}]


@pytest.fixture
def video(tmp_path):
    arquivo = tmp_path / "short.mp4"
    arquivo.write_bytes(b"video")
    return arquivo


def _props(video, *, segundos_depois: int):
    props = video.with_name("camada_final.props.json")
    props.write_text(json.dumps({"captions": _CAPTIONS}), encoding="utf-8")
    quando = video.stat().st_mtime + segundos_depois
    os.utime(props, (quando, quando))


def test_devolve_o_que_o_render_gravou(video):
    legenda_do_render.gravar(video, _CAPTIONS, "asr_local")

    legenda = legenda_do_render.ler(video)
    assert (legenda.captions, legenda.fonte) == (_CAPTIONS, "asr_local")


def test_registro_de_outro_arquivo_nao_serve(video):
    legenda_do_render.gravar(video, _CAPTIONS, "asr_local")
    video.write_bytes(b"outro video")

    assert legenda_do_render.ler(video) is None


def test_short_de_antes_do_registro_usa_as_props_da_camada(video):
    _props(video, segundos_depois=-60)

    legenda = legenda_do_render.ler(video)
    assert (legenda.captions, legenda.fonte) == (_CAPTIONS, "")


def test_props_de_um_render_cancelado_depois_nao_servem(video):
    _props(video, segundos_depois=60)

    assert legenda_do_render.ler(video) is None


def test_nada_na_pasta(video):
    assert legenda_do_render.ler(video) is None


def test_arquivo_que_sumiu_nao_tem_assinatura(video):
    video.unlink()

    assert legenda_do_render.assinatura(video) == ""


def test_falha_ao_gravar_nao_derruba_o_render(tmp_path):
    legenda_do_render.gravar(tmp_path / "pasta-que-nao-existe" / "short.mp4", _CAPTIONS, "x")
