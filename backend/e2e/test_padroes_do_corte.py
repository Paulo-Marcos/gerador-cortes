"""Os padrões do corte e a legenda do trecho, no app de verdade: o que vale é o que se vê."""

from __future__ import annotations

import json
import re
import urllib.request

import pytest
from playwright.sync_api import Locator, Page, expect

from e2e.dados import FIRE
from e2e.test_telas import (  # noqa: F401 — `api`, `app`, `navegador` e `pagina` são as fixtures da suíte
    TELAS,
    _abrir,
    api,
    app,
    navegador,
    pagina,
)

_TRECHO = "short-sugerido"
_AZUL = "#3b82f6"
# Quantos pixels cada arraste sobe a legenda.
_SUBIDA = 40
# O que não deve gravar não tem resposta a esperar: dá-se o tempo de sair o pedido.
_FOLGA_MS = 400
_FALA = [
    {"texto": f"palavra{n}", "inicio_seg": n * 0.5, "fim_seg": n * 0.5 + 0.49} for n in range(80)
]


def _pedir(url: str, metodo: str = "GET", corpo: dict | None = None):
    pedido = urllib.request.Request(  # noqa: S310 — só a API da suíte, em 127.0.0.1
        url,
        method=metodo,
        data=None if corpo is None else json.dumps(corpo).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(pedido, timeout=20) as resposta:  # noqa: S310
        return json.loads(resposta.read() or b"null")


@pytest.fixture
def padrao(api: str):  # noqa: F811
    """O corte com um palco padrão de legenda azul, em Anton."""
    payload = {
        "legenda_cor": _AZUL,
        "legenda_fonte": "Anton",
        "recortes": {"pessoa": {"x": 0, "y": 0, "w": 320, "h": 360}},
    }
    novo = {"nome": "Azul", "tipo": "palco_short", "payload": payload}
    preset = _pedir(f"{api}/presets/layout", "POST", novo)["id"]
    _pedir(f"{api}/shorts/corte/{FIRE}/palco-padrao", "PUT", {"preset_id": preset})
    yield preset
    _pedir(f"{api}/shorts/{_TRECHO}", "PATCH", dict.fromkeys(_LUGAR, 0))
    _pedir(f"{api}/presets/layout/{preset}", "DELETE")


_LUGAR = ("legenda_x", "legenda_y", "legenda_largura")


def _lugar(api: str) -> list[float]:  # noqa: F811
    trechos = _pedir(f"{api}/shorts/corte/{FIRE}")["shorts"]
    trecho = next(t for t in trechos if t["id"] == _TRECHO)
    return [trecho[campo] for campo in _LUGAR]


def _abrir_o_trecho(pagina: Page) -> None:  # noqa: F811
    pagina.route("**/transcricao", lambda r: r.fulfill(json={"fonte": "", "palavras": _FALA}))
    _abrir(pagina, TELAS["fire"])
    pagina.locator("video").first.evaluate("v => { v.currentTime = 6 }")


def _abrir_o_palco(pagina: Page) -> Locator:  # noqa: F811
    pagina.get_by_role("button", name="ajustar").first.click()
    pagina.get_by_role("button", name="Definir palco").click()
    legenda = pagina.get_by_role("dialog").locator(".cursor-grab")
    legenda.scroll_into_view_if_needed()
    return legenda


def _ouvir_gravacoes(pagina: Page) -> list[str]:  # noqa: F811
    gravacoes: list[str] = []
    pagina.on("request", lambda r: gravacoes.append(r.url) if r.method == "PATCH" else None)
    return gravacoes


def _arrastar(pagina: Page, legenda: Locator, dy: int) -> None:  # noqa: F811
    caixa = legenda.bounding_box()
    assert caixa
    x, y = caixa["x"] + caixa["width"] / 2, caixa["y"] + caixa["height"] / 2
    pagina.mouse.move(x, y)
    pagina.mouse.down()
    pagina.mouse.move(x, y + dy, steps=4)
    pagina.mouse.up()


def _arrastar_e_gravar(pagina: Page, legenda: Locator) -> None:  # noqa: F811
    with pagina.expect_response(lambda r: r.request.method == "PATCH"):
        _arrastar(pagina, legenda, -_SUBIDA)


def test_clicar_na_legenda_nao_a_tira_do_padrao_e_arrastar_grava(
    pagina: Page,  # noqa: F811
    api: str,  # noqa: F811
    padrao: str,
) -> None:
    _abrir_o_trecho(pagina)
    legenda = _abrir_o_palco(pagina)
    gravacoes = _ouvir_gravacoes(pagina)

    legenda.click()
    _arrastar(pagina, legenda, 0)
    pagina.wait_for_timeout(_FOLGA_MS)
    assert gravacoes == []
    assert _lugar(api) == [0, 0, 0]

    antes = legenda.bounding_box()
    _arrastar_e_gravar(pagina, legenda)
    depois = legenda.bounding_box()
    assert antes and depois
    assert abs(antes["y"] - _SUBIDA - depois["y"]) <= 2  # noqa: PLR2004
    assert _lugar(api)[1] > 0


def _corrente_na_cor_do_corte(onde: Page | Locator) -> None:
    """Uma palavra da legenda, a que está sendo dita, na cor e na fonte do palco do corte."""
    palavras = onde.get_by_text(re.compile(r"^\s*palavra\d+$"))
    expect(palavras.first).to_be_visible()
    estilos = palavras.evaluate_all(
        "nos => nos.map(n => [getComputedStyle(n).color, getComputedStyle(n).fontFamily])"
    )
    azuis = [fonte for cor, fonte in estilos if cor == "rgb(59, 130, 246)"]
    assert len(azuis) == 1, estilos
    assert "Anton" in azuis[0]


def test_toda_previa_mostra_a_legenda_que_o_corte_manda(
    pagina: Page,  # noqa: F811
    padrao: str,
) -> None:
    _abrir_o_trecho(pagina)
    expect(pagina.get_by_text("palavra12", exact=True)).to_be_visible()
    _corrente_na_cor_do_corte(pagina)

    pagina.get_by_title("Escrever o gancho que aparece").first.click()
    _corrente_na_cor_do_corte(pagina.get_by_role("dialog"))
    pagina.keyboard.press("Escape")
    expect(pagina.get_by_role("dialog")).to_have_count(0)

    pagina.get_by_label("Gancho padrão deste corte").locator("..").get_by_role(
        "button", name="novo"
    ).click()
    _corrente_na_cor_do_corte(pagina.get_by_role("dialog"))


def test_ctrl_z_com_o_editor_de_preset_aberto_nao_mexe_no_trecho_atras(
    pagina: Page,  # noqa: F811
    api: str,  # noqa: F811
    padrao: str,
) -> None:
    _abrir_o_trecho(pagina)
    _arrastar_e_gravar(pagina, _abrir_o_palco(pagina))
    gravado = _lugar(api)
    assert gravado[1] > 0
    pagina.keyboard.press("Escape")
    expect(pagina.get_by_role("dialog")).to_have_count(0)

    pagina.get_by_role("button", name="Editar o palco padrão").click()
    editor = pagina.get_by_role("dialog")
    expect(editor).to_be_visible()
    gravacoes = _ouvir_gravacoes(pagina)
    pagina.keyboard.press("Control+z")
    pagina.wait_for_timeout(_FOLGA_MS)
    assert gravacoes == []
    assert _lugar(api) == gravado


def test_trocar_o_arranjo_desenha_o_novo_e_o_proximo_ajuste_parte_dele(
    pagina: Page,  # noqa: F811
    api: str,  # noqa: F811
) -> None:
    recortes = {
        "pessoa": {"x": 0, "y": 0, "w": 320, "h": 360},
        "tela": {"x": 320, "y": 0, "w": 320, "h": 360},
    }
    _pedir(f"{api}/shorts/{_TRECHO}", "PATCH", {"recortes_palco": recortes})
    try:
        _abrir_o_trecho(pagina)
        _abrir_o_palco(pagina)
        modal = pagina.get_by_role("dialog")
        for nome, janelas in (("Pessoa em janela", 1), ("Dividida: tela em cima", 2)) * 3:
            with pagina.expect_response(lambda r: r.request.method == "PATCH"):
                modal.get_by_role("button", name=nome).first.click()
            with pagina.expect_response(lambda r: r.request.method == "PATCH"):
                modal.get_by_role("button", name="Diminuir o palco").click()
            trechos = _pedir(f"{api}/shorts/corte/{FIRE}")["shorts"]
            ajustes = next(t for t in trechos if t["id"] == _TRECHO)["ajustes_palco"]
            assert len(ajustes) == janelas, (nome, ajustes)
    finally:
        limpo = {"recortes_palco": {}, "ajustes_palco": {}, "arranjo_palco": ""}
        _pedir(f"{api}/shorts/{_TRECHO}", "PATCH", limpo)
