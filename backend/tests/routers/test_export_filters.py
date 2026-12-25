import pytest
from app.infrastructure.render.cinema_filters import FILTROS_CINEMA
from app.routers import export as export_router


@pytest.mark.asyncio
async def test_listar_filtros_usa_catalogo_do_dominio():
    resposta = await export_router.listar_filtros()

    filtros = resposta["filtros"]
    ids = {filtro["id"] for filtro in filtros}

    assert ids == set(FILTROS_CINEMA.keys())
    assert all("nome" in filtro for filtro in filtros)
    assert all("descricao" in filtro for filtro in filtros)
