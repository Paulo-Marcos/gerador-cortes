"""O enquadramento e a janela da "Pessoa em janela", do preset até o recorte que o render faz."""

import json

import pytest
from app.models import Corte, Short
from app.routers.presets import CriarPresetRequest, criar_preset
from app.services import palco_shorts as servico

from tests.services.test_palco_shorts_d487 import ambiente  # noqa: F401 — fixture

_PERTO = {"x": 750, "y": 350, "w": 300, "h": 300}
_LONGE = {"x": 420, "y": 0, "w": 1080, "h": 1080}
_JANELA = {"x": 97, "y": 449, "w": 889, "h": 889}


async def _trecho_no_padrao(fabrica, **do_trecho) -> None:
    payload = {
        "arranjo": "pessoa_em_janela",
        "recortes": {"pessoa": _PERTO},
        "ajustes": {"pessoa": _JANELA},
    }
    async with fabrica() as db:
        preset = await criar_preset(
            CriarPresetRequest(nome="P", tipo="palco_short", payload=payload), db
        )
        db.add(Short(id="s9", corte_id="c1", numero=9, inicio_seg=0.0, fim_seg=30.0, **do_trecho))
        (await db.get(Corte, "c1")).palco_padrao = preset["id"]
        await db.commit()


async def _recorte_do_render() -> tuple[dict, dict]:
    """O pedaço da live e a janela que o filtro do render usa."""
    [recorte] = (await servico.resolver_para_render("s9"))["plano"].recortes
    janela = {lado: getattr(recorte.slot, lado) for lado in ("x", "y", "w", "h")}
    return recorte.crop, janela


@pytest.mark.asyncio
async def test_o_trecho_herda_a_janela_e_o_enquadramento_do_preset(ambiente):  # noqa: F811
    await _trecho_no_padrao(ambiente)
    assert await _recorte_do_render() == (_PERTO, _JANELA)


@pytest.mark.asyncio
async def test_o_enquadramento_proprio_vence_e_a_janela_segue_herdada(ambiente):  # noqa: F811
    await _trecho_no_padrao(ambiente, recortes_palco=json.dumps({"pessoa": _LONGE}))
    assert await _recorte_do_render() == (_LONGE, _JANELA)
