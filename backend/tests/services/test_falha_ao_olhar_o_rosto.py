"""Nenhuma falha ao olhar o rosto derruba a prévia ou o render (RN-62)."""

import logging

import cv2
import pytest
from app.infrastructure.detector_rosto import DeteccaoIndisponivel
from app.infrastructure.rosto_na_regiao import LeituraDaRegiao
from app.services import palco_shorts, rosto_no_palco

from tests.services import test_acompanhar_rosto_no_short as base

fabrica, leitor = base.fabrica, base.leitor


async def _conferir_centro(short_id: str) -> str:
    """O render e a prévia saem, no centro. Devolve o motivo que a tela mostra."""
    assert await base._inicio(short_id) == base.CENTRO_DE_HOJE
    rosto = (await palco_shorts.plano_desenhavel(short_id))["rosto"]
    assert rosto["estado"] == "no_centro"
    return rosto["motivo"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "erro",
    [
        cv2.error("(-215:Assertion failed) !_src.empty()"),
        FileNotFoundError("bruto.mp4"),
        MemoryError(),
        DeteccaoIndisponivel("sem OpenCV"),
    ],
    ids=["opencv", "bruto apagado na leitura", "inesperado", "indisponivel"],
)
async def test_a_falha_volta_ao_centro_vai_ao_log_e_tenta_de_novo(
    fabrica, leitor, monkeypatch, caplog, erro
):
    short_id = await base._novo()
    ler = rosto_no_palco.ler_regiao

    async def _falhar(*_):
        raise erro

    monkeypatch.setattr(rosto_no_palco, "ler_regiao", _falhar)
    with caplog.at_level(logging.WARNING, logger=rosto_no_palco.__name__):
        motivo = await _conferir_centro(short_id)

    assert "não consegui olhar o vídeo" in motivo
    assert short_id[:8] in caplog.text
    monkeypatch.setattr(rosto_no_palco, "ler_regiao", ler)
    assert await base._inicio(short_id) == 192, "a falha não fica na memória"


@pytest.mark.asyncio
async def test_bruto_apagado_entre_achar_e_ler(fabrica, leitor, monkeypatch, tmp_path):
    """O `is_file` disse que havia; quando se foi ler, já não havia."""
    monkeypatch.setattr(rosto_no_palco, "_achar_bruto", lambda corte: tmp_path / "sumiu.mp4")

    assert "não consegui olhar o vídeo" in await _conferir_centro(await base._novo())


@pytest.mark.asyncio
async def test_verde_incerto_fica_no_centro_e_a_frase_diz_a_causa(fabrica, leitor, monkeypatch):
    short_id = await base._novo()
    ler = rosto_no_palco.ler_regiao

    async def _incerto(*pedido):
        return LeituraDaRegiao((await ler(*pedido)).quadros, (0.0, 1.0), verde_incerto=True)

    monkeypatch.setattr(rosto_no_palco, "ler_regiao", _incerto)

    motivo = await _conferir_centro(short_id)
    assert "não dá para saber se é o fundo atrás da pessoa ou a faixa da live" in motivo

    leitor.centros = []
    monkeypatch.setattr(rosto_no_palco, "_leituras", {})
    assert "0 de 12 quadros" in await _conferir_centro(short_id), "sem rosto, a causa é essa"
