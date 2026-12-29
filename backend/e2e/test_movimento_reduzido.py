"""Com "reduzir movimento" ligado no sistema, o que flutua abre e fecha na hora.

A regra estava escrita, mas perdia para a da animação, que é mais específica: a janela e o
menu animavam do mesmo jeito para quem pediu para não ver movimento (DIRECAO §3.5).
"""

from __future__ import annotations

from collections.abc import Callable

import pytest
from playwright.sync_api import Page, expect

from e2e.test_telas import TELAS, _abrir, api, app, navegador, pagina  # noqa: F401

pytestmark = pytest.mark.integration

# O ⋯ das listas não serve de prova: ele tem motor próprio e nunca animou.
_MENU_DA_CAPA = "Mais da capa do TikTok"

# Lenta, para nenhuma animação caber entre dois quadros e passar sem ser vista.
_ANIMACAO_LENTA = "* { animation-duration: 1s !important; }"

_ANOTAR_ANIMACOES = """() => {
  window.__animacoes = new Set();
  const anotar = () => {
    for (const animacao of document.getAnimations())
      if (['enter', 'exit'].includes(animacao.animationName))
        window.__animacoes.add(animacao.animationName);
    requestAnimationFrame(anotar);
  };
  anotar();
}"""


def _janela(pagina: Page) -> None:  # noqa: F811
    _abrir(pagina, TELAS["fire"])
    pagina.get_by_role("button", name="ajustar").first.click()


def _menu(pagina: Page) -> None:  # noqa: F811
    _abrir(pagina, TELAS["metadados"])


@pytest.mark.parametrize(
    ("preparar", "botao", "papel"),
    [(_janela, "Definir palco", "dialog"), (_menu, _MENU_DA_CAPA, "menu")],
    ids=["janela", "menu"],
)
@pytest.mark.parametrize(
    ("preferencia", "esperadas"),
    [("reduce", []), ("no-preference", ["enter", "exit"])],
)
def test_o_que_flutua_so_anima_para_quem_nao_pediu_menos_movimento(  # noqa: PLR0913
    pagina: Page,  # noqa: F811
    preparar: Callable[[Page], None],
    botao: str,
    papel: str,
    preferencia: str,
    esperadas: list[str],
) -> None:
    pagina.emulate_media(reduced_motion=preferencia)
    preparar(pagina)
    pagina.add_style_tag(content=_ANIMACAO_LENTA)
    pagina.evaluate(_ANOTAR_ANIMACOES)

    pagina.get_by_role("button", name=botao).click()
    flutuante = pagina.get_by_role(papel)
    expect(flutuante).to_be_visible()
    pagina.wait_for_timeout(300)
    pagina.keyboard.press("Escape")
    expect(flutuante).to_have_count(0)

    assert sorted(pagina.evaluate("[...window.__animacoes]")) == esperadas
