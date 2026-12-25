"""Sair de "Pessoa em janela" devolve a tela cheia, mesmo com o palco padrão ajustado."""

import json

import pytest
from app.models import LayoutPreset
from app.services import palco_shorts as servico
from app.services import shorts as shorts_servico

from tests.services import test_pessoa_em_janela_no_short as base

fabrica = base.fabrica

PEQUENA = {"x": 100, "y": 500, "w": 880, "h": 700}
CHEIA = {"x": 0, "y": 0, "w": 1080, "h": 1920}


async def _padrao(fabrica, **payload) -> None:
    async with fabrica() as db:
        (await db.get(LayoutPreset, "palco-janela")).payload = json.dumps(payload)
        await db.commit()
    await servico.escolher_palco_padrao("c1", "palco-janela")


async def _escolher(**campos) -> None:
    await shorts_servico.atualizar_short("s1", shorts_servico.AtualizarShortDTO(**campos))


@pytest.mark.asyncio
async def test_a_tela_cheia_nao_fica_presa_na_janela_do_palco_padrao(fabrica):
    await _padrao(fabrica, arranjo=base.CHAVE, ajustes={"pessoa": PEQUENA})
    await _escolher(arranjo_palco="cheia")

    assert await base._janela("s1") == CHEIA
    assert await base._janela("s2") == PEQUENA, "quem segue o padrão continua nele"


@pytest.mark.asyncio
async def test_o_tamanho_que_o_trecho_deu_a_tela_cheia_vale(fabrica):
    await _padrao(fabrica, arranjo=base.CHAVE, ajustes={"pessoa": PEQUENA})
    dele = {"x": 40, "y": 300, "w": 1000, "h": 1560}
    await _escolher(arranjo_palco="cheia", ajustes_palco={"pessoa": dele})

    assert await base._janela("s1") == dele


@pytest.mark.asyncio
async def test_entre_os_outros_arranjos_nada_muda(fabrica):
    """Short pronto não muda de tamanho: a herança entre eles segue como era."""
    await _padrao(fabrica, arranjo="dividida_insert", ajustes={"pessoa": PEQUENA})
    await _escolher(arranjo_palco="cheia")

    assert await base._janela("s1") == PEQUENA
