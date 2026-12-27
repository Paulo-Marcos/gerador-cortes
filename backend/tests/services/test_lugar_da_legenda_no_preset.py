"""O lugar da legenda guardado no preset chega aos trechos que herdam dele (RN-10).

Do payload que a tela manda ao plano que a prévia e o render leem.
"""

import pytest
from app.models import Corte, Short
from app.routers.presets import CriarPresetRequest, criar_preset
from app.services import palco_shorts as servico

from tests.services.test_palco_shorts_d487 import FACECAM, ambiente  # noqa: F401 — fixture

_LUGAR = {"legenda_x": 40.0, "legenda_y": 55.0, "legenda_largura": 72.0}
_SEM_LUGAR = {"legenda_x": 0.0, "legenda_y": 0.0, "legenda_largura": 0.0}


async def _padrao(fabrica, payload: dict, **do_trecho) -> None:
    """O corte passa a ter `payload` como palco padrão, com um trecho."""
    payload = {"recortes": {"pessoa": FACECAM}, **payload}
    pedido = CriarPresetRequest(nome="P", tipo="palco_short", payload=payload)
    async with fabrica() as db:
        preset = await criar_preset(pedido, db)
        db.add(Short(id="s9", corte_id="c1", numero=9, inicio_seg=0.0, fim_seg=30.0, **do_trecho))
        (await db.get(Corte, "c1")).palco_padrao = preset["id"]
        await db.commit()


async def _no_plano(rascunho: dict | None = None) -> dict:
    plano = await servico.plano_desenhavel("s9", palco_rascunho=rascunho)
    return {campo: plano[campo] for campo in _LUGAR}


@pytest.mark.asyncio
async def test_o_trecho_sem_lugar_proprio_herda_o_do_preset(ambiente):  # noqa: F811
    await _padrao(ambiente, _LUGAR)
    assert await _no_plano() == _LUGAR


@pytest.mark.asyncio
async def test_o_lugar_do_trecho_vence_e_seguir_o_padrao_devolve_a_heranca(ambiente):  # noqa: F811
    await _padrao(ambiente, _LUGAR, legenda_y=80.0)
    assert (await _no_plano())["legenda_y"] == 80.0
    await servico.seguir_palco_padrao_em_todos("c1")
    assert await _no_plano() == _LUGAR


@pytest.mark.asyncio
async def test_preset_de_antes_nao_decide_o_lugar(ambiente):  # noqa: F811
    await _padrao(ambiente, {"arranjo": "cheia"})
    assert await _no_plano() == _SEM_LUGAR


@pytest.mark.asyncio
async def test_a_previa_do_editor_usa_o_lugar_do_rascunho(ambiente):  # noqa: F811
    await _padrao(ambiente, {"arranjo": "cheia"})
    assert await _no_plano(_LUGAR) == _LUGAR
