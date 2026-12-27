"""D-1347: o aviso é do arquivo que o cartão mostra, e refazer esse arquivo o tira."""

from __future__ import annotations

import pytest
from app.services.render import render_short

from tests.services.test_short_sem_palco_avisa_d1347 import ambiente, bancada, bundles, jobs

__all__ = ["ambiente", "bancada", "bundles", "jobs"]

pytestmark = pytest.mark.asyncio


async def test_refazer_a_previa_com_o_gerador_de_pe_tira_o_aviso_dela(bancada):  # noqa: F811
    await render_short.renderizar_previa("s1")
    bancada.codigo = 0

    await render_short.renderizar_previa("s1")

    assert await bancada.no_card() is None


@pytest.mark.parametrize(("codigo_da_previa", "aviso"), [(0, None), (1, "previa")])
async def test_de_volta_a_aprovado_o_aviso_e_o_da_previa(bancada, codigo_da_previa, aviso):  # noqa: F811
    await render_short.renderizar_short("s1")
    await bancada.mudar_short(status="aprovado")
    bancada.codigo = codigo_da_previa

    await render_short.renderizar_previa("s1")

    assert await bancada.no_card() == aviso
