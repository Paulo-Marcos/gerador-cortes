"""Os cartões do Fire abrem já no lugar: nada que chega depois empurra o botão do operador.

O bloco "Padrões do corte" fica acima dos cartões e cresce a cada leitura que responde. Com
os cartões já na tela, o "ajustar" descia mais de 200 px entre mirar e clicar.
"""

from __future__ import annotations

import re
import time

from playwright.sync_api import Page, Route, expect

from e2e.dados import FIRE
from e2e.test_padroes_do_corte import padrao  # noqa: F401 — fixture
from e2e.test_telas import (  # noqa: F401 — as fixtures da suíte
    TELAS,
    api,
    app,
    navegador,
    pagina,
)

# Cada leitura chega num instante próprio, como numa máquina ocupada.
_ATRASO_SEG = {
    "gancho-padrao": 0.2,
    "palco-padrao": 0.4,
    "presets/layout": 0.6,
    "padrao-do-canal": 0.8,
}
_TOPOS_DO_AJUSTAR = """window.topos = [];
(function medir() {
    const botao = [...document.querySelectorAll('button')].find(
        (b) => b.textContent.trim() === 'ajustar');
    const topo = botao && Math.round(botao.getBoundingClientRect().top);
    if (botao && window.topos.at(-1) !== topo) window.topos.push(topo);
    requestAnimationFrame(medir);
})()"""
_LISTA_DE_FIRES = re.compile(r"/api/shorts/fires$")


def test_o_botao_ajustar_aparece_uma_vez_e_nao_sai_do_lugar(
    pagina: Page,  # noqa: F811
    padrao: str,  # noqa: F811
) -> None:
    def devagar(rota: Route) -> None:
        time.sleep(next(s for parte, s in _ATRASO_SEG.items() if parte in rota.request.url))
        rota.continue_()

    pagina.add_init_script(_TOPOS_DO_AJUSTAR)
    pagina.route(re.compile("|".join(_ATRASO_SEG)), devagar)
    pagina.goto(TELAS["fire"])
    padroes = pagina.get_by_role("region", name="Padrões do corte")
    expect(pagina.get_by_role("button", name="ajustar").first).to_be_visible()
    expect(padroes.get_by_text("escolhido neste corte")).to_be_visible()
    # O que não deve se mexer não avisa: dá-se o tempo da leitura mais lenta.
    pagina.wait_for_timeout(1000)

    assert len(pagina.evaluate("window.topos")) == 1


def test_padrao_que_nao_se_le_nao_esconde_os_cartoes(pagina: Page) -> None:  # noqa: F811
    pagina.route(
        re.compile(rf"/corte/{FIRE}/(palco|gancho)-padrao$"),
        lambda rota: rota.fulfill(status=500, json={"detail": "ocupado"}),
    )
    pagina.goto(TELAS["fire"])

    expect(pagina.get_by_role("button", name="ajustar").first).to_be_visible()
    expect(pagina.get_by_text("Não consegui carregar os padrões.")).to_be_visible()
    expect(pagina.get_by_role("button", name="ajustar").first).to_be_visible()


def test_a_lista_de_fires_demorando_nao_move_o_ajustar(pagina: Page) -> None:  # noqa: F811
    """Só ela demora: o cabeçalho que ela preenche também fica acima dos cartões."""
    presos: list[Route] = []
    pagina.add_init_script(_TOPOS_DO_AJUSTAR)
    pagina.route(_LISTA_DE_FIRES, presos.append)
    pagina.goto(TELAS["fire"])
    # O tempo de os cartões aparecerem antes da hora, se não esperassem.
    pagina.wait_for_timeout(1500)
    assert presos, "a tela tinha de ter pedido a lista de Fires"
    for rota in presos:
        rota.continue_()

    expect(pagina.get_by_role("button", name="ajustar").first).to_be_visible()
    pagina.wait_for_timeout(1000)

    assert len(pagina.evaluate("window.topos")) == 1


def test_a_lista_de_fires_que_falha_nao_segura_os_cartoes(pagina: Page) -> None:  # noqa: F811
    pedidos: list[Route] = []

    def falhar_e_prender_a_nova_tentativa(rota: Route) -> None:
        pedidos.append(rota)
        if len(pedidos) == 1:
            rota.fulfill(status=500, json={"detail": "ocupado"})

    pagina.route(_LISTA_DE_FIRES, falhar_e_prender_a_nova_tentativa)
    pagina.goto(TELAS["fire"])

    expect(pagina.get_by_role("button", name="ajustar").first).to_be_visible()
    pagina.unroute_all(behavior="ignoreErrors")
