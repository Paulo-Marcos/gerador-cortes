"""As várias versões do corte, uma por filtro, saíram do app; o filtro do render, não."""

from app.infrastructure.render.cinema_filters import FILTROS_CINEMA, get_filtro_vf
from app.main import app
from app.services.media_retention import SCRATCH_GLOBS


def test_as_rotas_das_versoes_por_filtro_nao_existem():
    caminhos = app.openapi()["paths"]

    assert "/api/export/corte/{corte_id}/versoes" not in caminhos
    assert "/api/export/corte/{corte_id}/processar-multiversion" not in caminhos


def test_o_filtro_escolhido_no_render_continua_no_catalogo():
    assert "/api/export/filtros" in app.openapi()["paths"]
    assert [f for f in FILTROS_CINEMA if get_filtro_vf(f)]


def test_a_limpeza_ainda_recolhe_as_pastas_ja_gravadas():
    """Quem gerou versões antes da remoção tem vídeo parado em `versoes/`."""
    assert "cortes/*/versoes" in SCRATCH_GLOBS
