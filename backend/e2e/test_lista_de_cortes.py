"""A linha do corte cabe na coluna dela em toda largura de janela (issue #689).

A coluna do corte fica com o que sobra das outras. Quando as etapas ganhavam coluna própria
cedo demais, a 1200 px, sobravam 86 px: o título quase sumia e "Shorts deste corte" passava por
cima da duração e da nota. Aqui se mede a tela dos dois lados do limiar, hoje em 1280 px.
"""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import Browser, expect

from e2e.dados import FIRE
from e2e.sondas import sobra_do_texto
from e2e.test_telas import (  # noqa: F401 — `api`, `app` e `navegador` são as fixtures da suíte
    TELAS,
    _abrir,
    _sem_rede_do_youtube,
    api,
    app,
    navegador,
)


@pytest.mark.parametrize("largura", [1024, 1200, 1279, 1280, 1366, 1440])
def test_o_atalho_dos_shorts_cabe_na_coluna_do_corte(
    navegador: Browser,  # noqa: F811
    app: str,  # noqa: F811
    largura: int,
) -> None:
    contexto = navegador.new_context(base_url=app, viewport={"width": largura, "height": 900})
    _sem_rede_do_youtube(contexto)
    pagina = contexto.new_page()
    try:
        _abrir(pagina, TELAS["cortes-da-live"])
        linha = pagina.locator(f"#corte-{FIRE}")
        atalho = linha.get_by_text(re.compile(r"^Shorts deste corte"))
        expect(atalho).to_be_visible()
        assert sobra_do_texto(atalho) <= 0
    finally:
        contexto.close()
