"""O atalho "Definir ▾ → preset" da escada espera o palco do nível, para o preset entrar inteiro."""

# As fixtures da suíte: o parâmetro que pede uma tem o nome dela.
# ruff: noqa: F401, F811

from __future__ import annotations

from collections.abc import Iterator

import pytest
from playwright.sync_api import Locator, Page, Route, expect

from e2e.test_padroes_do_corte import _pedir
from e2e.test_telas import TELAS, api, app, navegador, pagina

_LEITURA = "**/palco/do-escopo?**"
_AVISO = "Não consegui ler o palco."


@pytest.fixture
def presets(api: str) -> Iterator[None]:
    """Um preset com palco e um antigo, sem ele, nos dois modos: a escada abre no modo do corte."""
    rect = {"x": 0, "y": 0, "w": 960, "h": 1080}
    telas = {"crop_facecam": rect, "crop_tela": rect, "slot_facecam": rect, "slot_tela": rect}
    posicoes = {
        "posicionamento": {"compartilhada": {"telas": 2, **telas}},
        "posicionamento_full": {"full": {"crop": rect, "slot": rect}},
    }
    palco = {"palco": {"cabecalho": {"nome": "Do preset"}}}
    ids = [
        _pedir(
            f"{api}/presets/layout",
            "POST",
            {"nome": nome, "tipo": tipo, "payload": {**posicao, **extra}},
        )["id"]
        for tipo, posicao in posicoes.items()
        for nome, extra in (("Com palco", palco), ("Antigo", {}))
    ]
    yield
    for preset in ids:
        _pedir(f"{api}/presets/layout/{preset}", "DELETE")


def _abrir_o_menu(pagina: Page) -> Locator:
    # Sem o `_abrir`: ele espera a rede calar, e a leitura do palco pode estar presa.
    pagina.goto(TELAS["pos"])
    pagina.get_by_role("tab", name="Layout").click()
    # O primeiro é o do segmento; o segundo, o do corte.
    pagina.get_by_role("button", name="Definir — escolher preset").nth(1).click()
    return pagina.get_by_role("menu")


def _conferir_que_entra_inteiro(pagina: Page, item: Locator) -> None:
    with pagina.expect_response(lambda r: r.request.method == "PUT") as gravado:
        item.click()
    assert gravado.value.ok
    corpo = gravado.value.request.post_data_json
    assert corpo["escopo"] == "corte"
    assert corpo["componentes"]["cabecalho"]["nome"] == "Do preset"
    expect(pagina.get_by_role("button", name="Salvar", exact=True)).to_be_visible()


def test_o_preset_com_palco_espera_a_leitura_e_o_antigo_nao(pagina: Page, presets: None) -> None:
    presas: list[Route] = []
    pagina.route(_LEITURA, presas.append)
    menu = _abrir_o_menu(pagina)
    com_palco = menu.get_by_role("menuitem", name="Com palco")
    expect(com_palco).to_have_attribute("aria-disabled", "true")
    assert "Espere o palco" in (com_palco.get_attribute("title") or "")
    expect(menu.get_by_role("menuitem", name="Antigo")).not_to_have_attribute(
        "aria-disabled", "true"
    )
    com_palco.click(force=True)
    expect(menu).to_be_visible()
    expect(pagina.get_by_role("button", name="Salvar", exact=True)).to_have_count(0)

    assert presas
    # Tirar a rota solta as leituras presas.
    pagina.unroute(_LEITURA)
    expect(com_palco).not_to_have_attribute("aria-disabled", "true")
    _conferir_que_entra_inteiro(pagina, com_palco)


def test_a_leitura_que_falha_avisa_no_menu_e_o_teclado_tenta_de_novo(
    pagina: Page, presets: None
) -> None:
    pagina.route(_LEITURA, lambda rota: rota.fulfill(status=500, json={"detail": "ocupado"}))
    menu = _abrir_o_menu(pagina)
    com_palco = menu.get_by_role("menuitem", name="Com palco")
    expect(menu.get_by_text(_AVISO)).to_be_visible()
    expect(com_palco).to_have_attribute("aria-disabled", "true")

    pagina.unroute(_LEITURA)
    pagina.keyboard.press("End")
    expect(menu.get_by_role("menuitem", name="Tentar de novo")).to_be_focused()
    pagina.keyboard.press("Enter")
    expect(menu.get_by_text(_AVISO)).to_have_count(0)
    expect(menu).to_be_visible()
    # O item focado sumiu com o aviso: as setas ainda têm de chegar aos presets.
    pagina.keyboard.press("Home")
    expect(menu.get_by_role("menuitem").first).to_be_focused()
    _conferir_que_entra_inteiro(pagina, com_palco)


def test_a_faixa_do_modal_nao_diz_que_carrega_quando_a_leitura_falhou(pagina: Page) -> None:
    pagina.route(_LEITURA, lambda rota: rota.fulfill(status=500, json={"detail": "ocupado"}))
    pagina.goto(TELAS["pos"])
    pagina.get_by_role("tab", name="Layout").click()
    pagina.get_by_role("button", name="Definir", exact=True).nth(1).click()
    faixa = pagina.get_by_role("dialog", name="Posicionamento").get_by_label("Estilo do palco")
    expect(faixa.get_by_text(_AVISO)).to_be_visible()
    expect(faixa).to_contain_text("palco não lido")
    expect(faixa).not_to_contain_text("carregando")
