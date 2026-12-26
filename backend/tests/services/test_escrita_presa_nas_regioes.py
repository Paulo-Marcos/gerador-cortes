"""Enquanto uma edição converte as regiões, ninguém mais grava o corte (RN-72).

O UPDATE que "não muda nada" segura a escrita do SQLite. Sem ele, a troca do bruto e a
edição leriam o mesmo estado, e a última a gravar apagaria a outra.
"""

import asyncio

import pytest
from app.models import Corte
from app.services import regioes_do_bruto
from sqlalchemy import update

from tests.services.test_layout_segue_o_trecho import bancada  # noqa: F401 — fixture


@pytest.mark.asyncio
async def test_a_outra_gravacao_espera_a_conversao_terminar(bancada):  # noqa: F811
    await bancada.gerar_bruto()

    async def outra_gravacao():
        async with bancada.sessoes() as db:
            await db.execute(update(Corte).where(Corte.id == "c1").values(titulo_proposto="x"))
            await db.commit()

    async with bancada.sessoes() as db:
        corte = await db.get(Corte, "c1")
        regioes = [{"inicio": 1, "fim": 2, "modo": "full"}]
        await regioes_do_bruto.levar_o_que_a_tela_mandou(db, corte, {"regioes": regioes})
        outra = asyncio.create_task(outra_gravacao())
        await asyncio.sleep(0.3)
        assert not outra.done()
        await db.commit()
    await asyncio.wait_for(outra, 10)
    assert (await bancada.corte()).titulo_proposto == "x"
