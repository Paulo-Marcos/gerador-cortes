"""Todo campo do palco conta igual em toda parte: marca o trecho, é limpo e diz "onde eu parei".

Os campos saem da lista da tela (`aplicarPalco.ts`) e da herança do servidor: campo novo que
faltar em algum lugar reprova aqui, em vez de se perder calado ao salvar um preset.
"""

import re
from pathlib import Path

import pytest
from app.models import Short
from app.services import palco_shorts as servico
from app.services.resumo_dos_fires import edicao_por_corte

from tests.services.test_palco_shorts_d487 import ambiente  # noqa: F401 — fixture

_TELA = Path(__file__).parents[3] / "frontend/src/features/shorts/aplicarPalco.ts"
_LINHA = re.compile(r"\{ noPreset: '(\w+)', noTrecho: '(\w+)', vazio: ([^ ]+) \}")
CAMPOS = [achado.groups() for achado in _LINHA.finditer(_TELA.read_text(encoding="utf-8"))]
_MEXIDO = {"''": "x", "{}": '{"pessoa": {"x": 1, "y": 1, "w": 9, "h": 9}}', "0": 50.0}


async def _trecho(fabrica, **campos) -> None:
    async with fabrica() as db:
        db.add(Short(id="s9", corte_id="c1", numero=9, inicio_seg=0.0, fim_seg=30.0, **campos))
        await db.commit()


async def _mexido(fabrica) -> bool:
    async with fabrica() as db:
        return (await edicao_por_corte(db, ["c1"])).get("c1", False)


def test_a_tela_e_a_heranca_do_servidor_tem_os_mesmos_campos():
    # Os recortes se herdam região a região, por outro caminho.
    assert {no_preset for no_preset, _, _ in CAMPOS} == {*servico.CAMPOS_HERDADOS, "recortes"}


@pytest.mark.asyncio
async def test_o_trecho_intocado_nao_conta_como_mexido(ambiente):  # noqa: F811
    await _trecho(ambiente)
    assert not await _mexido(ambiente)
    assert (await servico.descrever_palco_padrao("c1"))["customizados"] == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("campo", "vazio"),
    [*((no_trecho, vazio) for _, no_trecho, vazio in CAMPOS), ("palco_preset", "''")],
)
async def test_cada_campo_marca_o_trecho_e_seguir_o_padrao_o_limpa(ambiente, campo, vazio):  # noqa: F811
    await _trecho(ambiente, **{campo: _MEXIDO[vazio]})
    assert await _mexido(ambiente)
    assert (await servico.descrever_palco_padrao("c1"))["customizados"] == 1
    await servico.seguir_palco_padrao_em_todos("c1")
    assert not await _mexido(ambiente)
    assert (await servico.descrever_palco_padrao("c1"))["customizados"] == 0


@pytest.mark.asyncio
async def test_o_editor_de_preset_simula_todos_os_campos(ambiente):  # noqa: F811
    await _trecho(ambiente)
    async with ambiente() as db:
        aceitos = servico._campos_de_palco(await db.get(Short, "s9"), None)
    assert {no_trecho for _, no_trecho, _ in CAMPOS} <= set(aceitos)
