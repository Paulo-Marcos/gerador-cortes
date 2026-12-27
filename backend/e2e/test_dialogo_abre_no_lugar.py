"""O diálogo aparece e some no lugar dele, sem deslizar pela tela.

A animação de entrada trocava o `transform` que centraliza a janela: ela nascia com o canto
no meio da tela e voava até o lugar. Quem abria o palco e já pegava a legenda clicava onde
ela tinha acabado de passar, e o arraste não gravava nada.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from e2e.test_padroes_do_corte import (  # noqa: F401
    _abrir_o_palco,
    _abrir_o_trecho,
    _lugar,
    api,
    app,
    navegador,
    padrao,
    pagina,
)

pytestmark = pytest.mark.integration

# Na velocidade de verdade a abertura dura 240 ms, e pegar o meio dela seria sorte.
_ANIMACAO_LENTA = "[role=dialog] { animation-duration: 2s !important; }"

# O que uma mão leva entre pôr o ponteiro na legenda e apertar.
_ENTRE_MIRAR_E_APERTAR_MS = 150

_ANOTAR_ONDE_PASSOU = """() => {
  window.__quadros = [];
  const anotar = () => {
    const dialogo = document.querySelector('[role=dialog]');
    if (dialogo) {
      const { x, y, width, height } = dialogo.getBoundingClientRect();
      window.__quadros.push([dialogo.dataset.state, x + width / 2, y + height / 2]);
    }
    requestAnimationFrame(anotar);
  };
  anotar();
}"""


def test_a_janela_do_palco_abre_e_fecha_sem_sair_do_lugar(pagina: Page, padrao: str) -> None:  # noqa: F811
    _abrir_o_trecho(pagina)
    pagina.add_style_tag(content=_ANIMACAO_LENTA)
    pagina.evaluate(_ANOTAR_ONDE_PASSOU)
    _abrir_o_palco(pagina)
    pagina.wait_for_timeout(2200)
    pagina.keyboard.press("Escape")
    expect(pagina.get_by_role("dialog")).to_have_count(0)

    quadros = pagina.evaluate("window.__quadros")
    for estado in ("open", "closed"):
        centros = [(x, y) for e, x, y in quadros if e == estado]
        assert len(centros) > 5, f"{estado}: a animação não foi vista"  # noqa: PLR2004
        # Ela cresce um pouco ao abrir, a partir do meio: o centro é que não anda.
        andou = max(max(eixo) - min(eixo) for eixo in zip(*centros, strict=True))
        assert andou <= 1, f"{estado}: o centro andou {andou:.0f} px"


def test_arrastar_a_legenda_com_a_janela_ainda_abrindo_grava(
    pagina: Page,  # noqa: F811
    api: str,  # noqa: F811
    padrao: str,  # noqa: F811
) -> None:
    _abrir_o_trecho(pagina)
    pagina.add_style_tag(content=_ANIMACAO_LENTA)
    pagina.get_by_role("button", name="ajustar").first.click()
    pagina.get_by_role("button", name="Definir palco").click()
    # `evaluate` mede na hora; as ações do Playwright esperariam a janela parar.
    legenda = pagina.get_by_role("dialog").locator(".cursor-grab")
    caixa = legenda.evaluate("no => no.getBoundingClientRect().toJSON()")
    x, y = caixa["x"] + caixa["width"] / 2, caixa["y"] + caixa["height"] / 2
    pagina.mouse.move(x, y)
    pagina.wait_for_timeout(_ENTRE_MIRAR_E_APERTAR_MS)
    with pagina.expect_response(lambda r: r.request.method == "PATCH", timeout=5000):
        pagina.mouse.down()
        pagina.mouse.move(x, y - 60, steps=4)
        pagina.mouse.up()
    assert _lugar(api)[1] > 0
