"""Os presets do modal de posição do horizontal esperam o palco ser lido."""

# As fixtures da suíte: o parâmetro que pede uma tem o nome dela.
# ruff: noqa: F401, F811

from __future__ import annotations

from playwright.sync_api import Locator, Page, Route, expect

from e2e.test_padroes_do_corte import _pedir
from e2e.test_telas import TELAS, api, app, navegador, pagina

_LEITURA = "**/palco/do-escopo?**"


def _abrir_o_posicionamento(pagina: Page) -> Locator:
    # Sem o `_abrir`: ele espera a rede calar, e a leitura do palco pode estar presa.
    pagina.goto(TELAS["pos"])
    pagina.get_by_role("tab", name="Layout").click()
    # O primeiro é o do segmento; o segundo, o do corte.
    pagina.get_by_role("button", name="Definir", exact=True).nth(1).click()
    return pagina.get_by_role("dialog", name="Posicionamento")


def test_salvar_e_aplicar_esperam_a_primeira_leitura_do_palco(pagina: Page, api: str) -> None:
    presas: list[Route] = []
    pagina.route(_LEITURA, presas.append)
    modal = _abrir_o_posicionamento(pagina)
    salvar = modal.get_by_role("button", name="Salvar como novo")
    lista = modal.get_by_role("combobox", name="Preset do estilo")
    expect(salvar).to_be_disabled()
    expect(lista).to_be_disabled()
    expect(modal.get_by_role("button", name="Aplicar e fechar")).to_be_enabled()

    assert presas
    # Tirar a rota solta as leituras presas.
    pagina.unroute(_LEITURA)
    expect(salvar).to_be_enabled()
    expect(lista).to_be_enabled()
    salvar.click()
    pagina.get_by_role("textbox", name="Nome").fill("Espera")
    with pagina.expect_response(lambda r: r.request.method == "POST") as resposta:
        pagina.get_by_role("button", name="Salvar", exact=True).click()
    preset = resposta.value.json()
    try:
        assert preset["payload"]["palco"]["cards"]
    finally:
        _pedir(f"{api}/presets/layout/{preset['id']}", "DELETE")


def test_a_leitura_que_falha_avisa_e_deixa_tentar_de_novo(pagina: Page) -> None:
    pagina.route(_LEITURA, lambda rota: rota.fulfill(status=500, json={"detail": "ocupado"}))
    modal = _abrir_o_posicionamento(pagina)
    salvar = modal.get_by_role("button", name="Salvar como novo")
    expect(modal.get_by_text("Não consegui ler o palco.")).to_be_visible()
    expect(salvar).to_be_disabled()

    pagina.unroute(_LEITURA)
    modal.get_by_role("button", name="Tentar de novo").click()
    expect(salvar).to_be_enabled()
    expect(modal.get_by_text("Não consegui ler o palco.")).to_have_count(0)
