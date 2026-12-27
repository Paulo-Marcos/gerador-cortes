"""RN-81 no app de verdade: o corte sem palco próprio herda o da live, senão o do canal."""

from __future__ import annotations

import os

import pytest
from playwright.sync_api import Locator, Page, expect

from e2e.dados import FIRE
from e2e.test_padroes_do_corte import _abrir_o_palco, _pedir
from e2e.test_telas import (  # noqa: F401 — `api`, `app`, `navegador` e `pagina` são as fixtures da suíte
    TELAS,
    _abrir,
    api,
    app,
    navegador,
    pagina,
)

_RECORTES = {"pessoa": {"x": 0, "y": 0, "w": 320, "h": 360}}


@pytest.fixture
def palcos(api: str):  # noqa: F811
    """Um palco azul, com janela, e um rosa, sem nenhuma."""
    ids = {}
    for nome, cor, recortes in (("Azul", "#3b82f6", _RECORTES), ("Rosa", "#ff5a72", {})):
        payload = {"legenda_cor": cor, "recortes": recortes, "palco": {}}
        novo = {"nome": nome, "tipo": "palco_short", "payload": payload}
        ids[nome] = _pedir(f"{api}/presets/layout", "POST", novo)["id"]
    yield ids
    for preset in ids.values():
        _pedir(f"{api}/presets/layout/{preset}", "DELETE")


def _padrao(api: str) -> dict:  # noqa: F811
    return _pedir(f"{api}/shorts/corte/{FIRE}/palco-padrao")


def _escolher(pagina: Page, degrau: str, nome: str) -> None:  # noqa: F811
    grupo = pagina.get_by_role("group", name=degrau)
    grupo.get_by_role("button", name="Definir — escolher preset").click()
    with pagina.expect_response(lambda r: r.request.method == "PUT"):
        pagina.get_by_role("menuitem", name=nome).click()


def _fotografar(pagina: Page, nome: str) -> None:  # noqa: F811
    """Só quando pedido, e numa pasta de fora do repositório."""
    if pasta := os.environ.get("E2E_FOTOS"):
        pagina.screenshot(path=f"{pasta}/{nome}.png")


def test_o_corte_herda_da_live_e_do_canal_sem_nada_gravado_nele(
    pagina: Page,  # noqa: F811
    api: str,  # noqa: F811
    palcos: dict[str, str],
) -> None:
    _abrir(pagina, TELAS["fire"])
    bloco = pagina.get_by_role("region", name="Padrões do corte")
    select = bloco.locator("select[name=palco_padrao]")
    vazia: Locator = select.locator("option[value='']")
    expect(vazia).to_have_text("cada trecho decide")

    # O canal, com um palco sem janela marcada: pergunta antes.
    avisos: list[str] = []
    pagina.on("dialog", lambda d: (avisos.append(d.message), d.accept()))
    bloco.get_by_role("button", name="definir para a live ou o canal").click()
    _escolher(pagina, "Palco do canal", "Rosa")
    expect(vazia).to_have_text("padrão do canal (Rosa)")
    assert "não tem janela marcada" in avisos[0]
    _fotografar(pagina, "canal")

    # A live vence o canal, e a legenda anda junto.
    _escolher(pagina, "Palco da live", "Azul")
    expect(vazia).to_have_text("padrão da live (Azul)")
    expect(bloco).to_contain_text("vem do palco “Azul”, da live")
    expect(bloco.get_by_role("group", name="Palco da live")).to_contain_text("em uso")
    _fotografar(pagina, "live")
    assert len(avisos) == 1
    lido = _padrao(api)
    assert (lido["palco_padrao"], lido["ajustes_do_corte"]) == ("", False)
    assert lido["herda"]["origem"] == "live"

    # O corte vence a live; voltar a herdar não deixa nada preso nele.
    with pagina.expect_response(lambda r: r.request.method == "PUT" and "do-escopo" in r.url):
        select.select_option(label="Rosa")
    expect(bloco).to_contain_text("escolhido neste corte")
    expect(select).to_be_enabled()
    with pagina.expect_response(lambda r: r.request.method == "PUT"):
        select.select_option(value="")
    expect(bloco).to_contain_text("palco da live")
    assert _padrao(api)["ajustes_do_corte"] is False

    # O lápis no herdado avisa que o preset é de todos.
    bloco.get_by_role("button", name="Editar o palco padrão").click()
    editor = pagina.get_by_role("dialog")
    expect(editor).to_contain_text('Editar o palco "Azul" — da live')
    expect(editor).to_contain_text("Este é o palco da live")
    expect(editor.locator("input[name=virar_padrao]")).not_to_be_checked()
    _fotografar(pagina, "lapis")
    pagina.keyboard.press("Escape")

    # Tirar o da live cai no do canal; tirar o do canal volta ao automático.
    bloco.get_by_role("button", name="Tirar o palco da live").click()
    expect(vazia).to_have_text("padrão do canal (Rosa)")
    bloco.get_by_role("button", name="Tirar o palco do canal").click()
    expect(vazia).to_have_text("cada trecho decide")


def test_apagar_o_palco_herdado_atualiza_o_modal_aberto(
    pagina: Page,  # noqa: F811
    api: str,  # noqa: F811
) -> None:
    """O contorno da live chega ao modal; apagado o preset, vale o do canal, sem nada no corte."""
    payload = {"recortes": _RECORTES, "palco": {"contorno_short": 7}}
    novo = {"nome": "Sete", "tipo": "palco_short", "payload": payload}
    preset = _pedir(f"{api}/presets/layout", "POST", novo)["id"]
    projeto = _pedir(f"{api}/cortes/{FIRE}")["projeto_id"]
    _pedir(f"{api}/presets/palco/padrao-da-live/{projeto}", "PUT", {"preset_id": preset})

    _abrir(pagina, TELAS["fire"])
    _abrir_o_palco(pagina)
    contorno = pagina.locator("#palco-contorno")
    expect(contorno).to_have_value("7")
    avisos: list[str] = []
    pagina.on("dialog", lambda d: (avisos.append(d.message), d.accept()))
    pagina.get_by_role("button", name="Apagar Sete").click()
    expect(contorno).not_to_have_value("7")
    assert "1 live" in avisos[0]
    pagina.wait_for_timeout(1200)  # a folga da gravação automática
    lido = _padrao(api)
    assert (lido["da_live"], lido["ajustes_do_corte"]) == ("", False)
