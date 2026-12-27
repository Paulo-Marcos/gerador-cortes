"""O que aponta para um preset aponta para algo que existe, e a marca "preset X" diz a verdade."""

import json

import pytest
from app.models import Corte, LayoutPreset, Short
from app.routers.presets import deletar_preset
from app.services import palco_shorts, shorts

from tests.services.test_palco_shorts_d487 import ambiente  # noqa: F401 — fixture


async def _semear(fabrica) -> None:
    async with fabrica() as db:
        for id_, tipo in (
            ("palco-a", "palco_short"),
            ("gancho-a", "gancho_short"),
            ("recortes-a", "enquadramento_duo"),
        ):
            db.add(
                LayoutPreset(id=id_, nome=id_, tipo=tipo, payload=json.dumps({"cor": "#facc15"}))
            )
        db.add(
            Short(
                id="s9",
                corte_id="c1",
                numero=9,
                inicio_seg=0.0,
                fim_seg=30.0,
                arranjo_palco="cheia",
                palco_short_preset="palco-a",
                palco_preset="recortes-a",
            )
        )
        corte = await db.get(Corte, "c1")
        corte.palco_padrao = "palco-a"
        corte.gancho_padrao = "gancho-a"
        corte.palco_short_preset = "recortes-a"
        await db.commit()


async def _apagar(fabrica, preset_id: str) -> tuple[Corte, Short]:
    async with fabrica() as db:
        await deletar_preset(preset_id, db)
        await db.commit()
    async with fabrica() as db:
        return await db.get(Corte, "c1"), await db.get(Short, "s9")


@pytest.mark.asyncio
async def test_apagar_o_gancho_do_corte_o_devolve_a_heranca(ambiente):  # noqa: F811
    await _semear(ambiente)
    corte, _ = await _apagar(ambiente, "gancho-a")

    assert corte.gancho_padrao == ""
    assert corte.palco_padrao == "palco-a"
    assert (await palco_shorts.descrever_gancho_padrao("c1"))["gancho_padrao"] == ""


@pytest.mark.asyncio
async def test_apagar_o_palco_solta_o_corte_e_nao_muda_o_que_o_trecho_copiou(ambiente):  # noqa: F811
    await _semear(ambiente)
    corte, short = await _apagar(ambiente, "palco-a")

    assert corte.palco_padrao == ""
    assert short.palco_short_preset == ""
    assert short.arranjo_palco == "cheia"


@pytest.mark.asyncio
async def test_apagar_o_preset_de_recortes_solta_corte_e_trecho(ambiente):  # noqa: F811
    await _semear(ambiente)
    corte, short = await _apagar(ambiente, "recortes-a")

    assert corte.palco_short_preset == ""
    assert short.palco_preset == ""


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "mudanca",
    [
        {"ajustes_palco": {"pessoa": {"x": 0, "y": 900, "w": 900, "h": 800}}},
        {"palco_preset": "recortes-a"},
    ],
)
async def test_mexer_nas_janelas_tira_a_marca_do_preset(ambiente, monkeypatch, mudanca):  # noqa: F811
    await _semear(ambiente)
    monkeypatch.setattr(shorts, "AsyncSessionLocal", ambiente)

    salvo = await shorts.atualizar_short("s9", shorts.AtualizarShortDTO(**mudanca))

    assert salvo["palco_short_preset"] == ""
