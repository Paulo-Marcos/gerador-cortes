"""D-1351: qual elemento o seletor de criar escolhe, num navegador de verdade.

A barra de hoje foi MEDIDA em 29/12/2026: `<a role="link" href="#">` visível, com
o `<svg aria-label="Postar">` dentro. Nas barras antigas o "Novo post" manda, e
um "Postar" (menu escondido) ou "Post" que venha antes no DOM não pode roubar o
clique.
"""

import pytest
from app.services.instagram_reels import SELETORES


def _item(rotulo, *, escondido=False):
    estilo = ' style="display:none"' if escondido else ""
    return f'<a role="link" href="#"{estilo}><svg aria-label="{rotulo}" width="24" height="24"></svg></a>'


@pytest.fixture(scope="module")
def aba():
    playwright = pytest.importorskip("playwright.sync_api")
    with playwright.sync_playwright() as pw:
        for canal in ("msedge", "chrome", None):
            try:
                navegador = pw.chromium.launch(channel=canal, timeout=30_000)
            except playwright.Error:
                continue
            yield navegador.new_page()
            navegador.close()
            return
        pytest.skip("nenhum navegador do Playwright nesta maquina")


def _escolhido(aba, *itens):
    aba.set_content("".join(itens))
    return aba.locator(SELETORES["botao_criar"]).first.locator("svg").get_attribute("aria-label")


def test_na_barra_de_hoje_o_alvo_e_o_postar(aba):
    assert _escolhido(aba, _item("Página inicial"), _item("Postar"), _item("Anúncio")) == "Postar"


def test_menu_postar_escondido_antes_do_novo_post_nao_rouba_o_clique(aba):
    assert _escolhido(aba, _item("Postar", escondido=True), _item("Novo post")) == "Novo post"


def test_link_post_antes_do_new_post_nao_rouba_o_clique(aba):
    assert _escolhido(aba, _item("Post"), _item("New post")) == "New post"
