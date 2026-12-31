"""O "Definir palco" com o plano demorando: a tela espera, e o que ela grava é o que vale."""

from __future__ import annotations

import time

from playwright.sync_api import Page, expect

from e2e.dados import FIRE
from e2e.rede import esperar_a_rede_calar
from e2e.test_padroes_do_corte import (  # noqa: F401 — `padrao` é fixture
    _TRECHO,
    _abrir_o_palco,
    _abrir_o_trecho,
    _pedir,
    padrao,
)
from e2e.test_telas import api, app, navegador, pagina  # noqa: F401 — as fixtures da suíte

_ESPERA_SEG = 1.0
_VERDE = "rgb(106, 170, 132)"


def _atrasar_o_plano(pagina: Page) -> None:  # noqa: F811
    def devagar(rota) -> None:  # noqa: ANN001
        time.sleep(_ESPERA_SEG)
        rota.continue_()

    pagina.route(f"**/shorts/{_TRECHO}/palco", devagar)


def test_os_botoes_de_tamanho_esperam_o_plano_novo(
    pagina: Page,  # noqa: F811
    api: str,  # noqa: F811
    padrao: str,  # noqa: F811
) -> None:
    _abrir_o_trecho(pagina)
    _abrir_o_palco(pagina)
    modal = pagina.get_by_role("dialog")
    diminuir = modal.get_by_role("button", name="Diminuir o palco")
    try:
        with pagina.expect_response(lambda r: r.request.method == "PATCH"):
            diminuir.click()
        expect(diminuir).to_be_enabled()
        esperar_a_rede_calar(pagina)
        _atrasar_o_plano(pagina)
        modal.get_by_role("button", name="voltar ao tamanho do arranjo").click()
        expect(diminuir).to_be_disabled()
        expect(diminuir).to_be_enabled()
        expect(modal.get_by_text("100%", exact=True).first).to_be_visible()
    finally:
        pagina.unroute_all(behavior="wait")
        _pedir(f"{api}/shorts/{_TRECHO}", "PATCH", {"ajustes_palco": {}})


def test_a_cor_escolhida_chega_ao_player_antes_do_plano(
    pagina: Page,  # noqa: F811
    api: str,  # noqa: F811
    padrao: str,  # noqa: F811
) -> None:
    _abrir_o_trecho(pagina)
    _abrir_o_palco(pagina)
    esperar_a_rede_calar(pagina)
    presos: list = []
    pagina.route(f"**/shorts/{_TRECHO}/palco", presos.append)
    try:
        with pagina.expect_response(lambda r: r.request.method == "PATCH"):
            pagina.get_by_role("dialog").get_by_label("Cor da legenda: verde do palco").click()
        pagina.keyboard.press("Escape")
        expect(pagina.get_by_role("dialog")).to_have_count(0)
        corrente = pagina.get_by_text("palavra12", exact=True)
        expect(corrente).to_have_css("color", _VERDE)
        assert presos, "o plano novo tinha de estar a caminho"
    finally:
        for rota in presos:
            rota.continue_()
        pagina.unroute_all(behavior="ignoreErrors")
        _pedir(f"{api}/shorts/{_TRECHO}", "PATCH", {"legenda_cor": ""})


def test_regravar_o_preset_num_trecho_que_o_segue_nao_o_esvazia(
    pagina: Page,  # noqa: F811
    api: str,  # noqa: F811
    padrao: str,  # noqa: F811
) -> None:
    def do_preset() -> dict:
        presets = _pedir(f"{api}/presets/layout?tipo=palco_short")
        return next(p for p in presets if p["id"] == padrao)["payload"]

    antes = do_preset()
    _abrir_o_trecho(pagina)
    _abrir_o_palco(pagina)
    linha = pagina.get_by_role("dialog").get_by_role("listitem").filter(has_text="Azul")
    with pagina.expect_response(lambda r: r.request.method in ("PATCH", "PUT")):
        linha.get_by_role("button", name="regravar").click()
    depois = do_preset()
    assert {campo: depois.get(campo) for campo in antes} == antes
    assert _pedir(f"{api}/shorts/corte/{FIRE}/palco-padrao")["palco_padrao"] == padrao


def test_regravar_com_outro_preset_de_recortes_nao_tira_o_palco_de_quem_segue(
    pagina: Page,  # noqa: F811
    api: str,  # noqa: F811
    padrao: str,  # noqa: F811
) -> None:
    regiao = {"x": 10, "y": 20, "w": 300, "h": 300}
    corpo = {"nome": "Recortes", "tipo": "palco_short", "payload": {"recortes": {"pessoa": regiao}}}
    outro = _pedir(f"{api}/presets/layout", "POST", corpo)["id"]
    try:
        _pedir(f"{api}/shorts/{_TRECHO}", "PATCH", {"palco_preset": outro})
        mostrado = _pedir(f"{api}/shorts/{_TRECHO}/palco")["regioes"]
        assert mostrado
        _abrir_o_trecho(pagina)
        _atrasar_o_plano(pagina)
        _abrir_o_palco(pagina)
        linha = pagina.get_by_role("dialog").get_by_role("listitem").filter(has_text="Azul")
        with pagina.expect_response(lambda r: r.request.method in ("PATCH", "PUT")):
            linha.get_by_role("button", name="regravar").click()
        presets = _pedir(f"{api}/presets/layout?tipo=palco_short")
        payload = next(p for p in presets if p["id"] == padrao)["payload"]
        assert payload["recortes"] == mostrado
        assert _pedir(f"{api}/shorts/short-aprovado/palco")["regioes"]
    finally:
        pagina.unroute_all(behavior="ignoreErrors")
        _pedir(f"{api}/shorts/{_TRECHO}", "PATCH", {"palco_preset": ""})
        _pedir(f"{api}/presets/layout/{outro}", "DELETE")
