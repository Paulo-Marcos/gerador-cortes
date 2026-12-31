"""A espera da suíte ignora o vídeo que não termina, e só ele."""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, Route, expect

from e2e.dados import FIRE
from e2e.rede import esperar_a_rede_calar, ouvir_a_rede
from e2e.test_telas import (  # noqa: F401 — as fixtures da suíte
    TELAS,
    _abrir,
    api,
    app,
    navegador,
    pagina,
)


def test_o_video_que_nao_termina_nao_segura_a_tela(pagina: Page) -> None:  # noqa: F811
    presos: list[Route] = []
    pagina.route("**/*.mp4*", presos.append)

    _abrir(pagina, TELAS["fire"])

    assert presos, "a tela tinha de ter pedido o vídeo"
    expect(pagina.get_by_role("button", name="ajustar").first).to_be_visible()
    pagina.unroute_all(behavior="ignoreErrors")


def test_a_espera_segura_enquanto_uma_leitura_nao_responde(pagina: Page) -> None:  # noqa: F811
    presos: list[Route] = []
    pagina.route(f"**/api/shorts/corte/{FIRE}", presos.append)
    ouvir_a_rede(pagina)
    pagina.goto(TELAS["fire"])

    with pytest.raises(TimeoutError, match=FIRE):
        esperar_a_rede_calar(pagina, prazo_s=3)

    assert presos
    for rota in presos:
        rota.continue_()
    pagina.unroute_all(behavior="wait")
    esperar_a_rede_calar(pagina)
    expect(pagina.get_by_role("button", name="ajustar").first).to_be_visible()


def test_a_espera_pede_meio_segundo_de_silencio(pagina: Page) -> None:  # noqa: F811
    ouvir_a_rede(pagina)
    pagina.goto(TELAS["biblioteca"])
    esperar_a_rede_calar(pagina)

    # Pedidos encadeados, com folgas menores que meio segundo entre um e outro.
    pagina.evaluate(
        "url => { let n = 0; const outro = () => fetch(url).finally(() => {"
        " if (++n < 4) setTimeout(outro, 250); else window.acabou = true; }); void outro(); }",
        TELAS["biblioteca"],
    )
    esperar_a_rede_calar(pagina)

    assert pagina.evaluate("window.acabou === true")
