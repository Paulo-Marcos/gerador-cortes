"""RN-81: regravar um preset antes de o palco do corte chegar não o esvazia."""

from __future__ import annotations

import re

from playwright.sync_api import Page, Route, expect

from e2e.dados import FIRE
from e2e.test_padroes_do_corte import _abrir_o_palco, _pedir
from e2e.test_telas import (  # noqa: F401 — `api`, `app`, `navegador` e `pagina` são as fixtures da suíte
    TELAS,
    api,
    app,
    navegador,
    pagina,
)


def test_regravar_espera_a_primeira_leitura_do_palco(
    pagina: Page,  # noqa: F811
    api: str,  # noqa: F811
) -> None:
    recortes = {"pessoa": {"x": 0, "y": 0, "w": 320, "h": 360}}
    payload = {"recortes": recortes, "palco": {"contorno_short": 7}}
    novo = {"nome": "Espera", "tipo": "palco_short", "payload": payload}
    preset = _pedir(f"{api}/presets/layout", "POST", novo)["id"]
    presas: list[Route] = []
    pagina.route("**/palco/do-escopo?**", presas.append)
    pagina.on("dialog", lambda d: d.accept())
    try:
        # Sem o `_abrir`: ele espera a rede calar, e a leitura do palco está presa.
        pagina.goto(TELAS["fire"])
        _abrir_o_palco(pagina)
        linha = pagina.get_by_role("listitem").filter(has_text="Espera")
        regravar = linha.get_by_role("button", name="regravar")
        aplicar = linha.get_by_role("button", name="aplicar", exact=True)
        expect(regravar).to_be_disabled()
        expect(aplicar).to_be_disabled()

        assert presas
        # Tirar a rota solta as leituras presas.
        pagina.unroute("**/palco/do-escopo?**")
        expect(aplicar).to_be_enabled()
        expect(regravar).to_be_enabled()
        with pagina.expect_response(lambda r: r.request.method == "PUT"):
            regravar.click()
        presets = _pedir(f"{api}/presets/layout?tipo=palco_short")
        gravado = next(p for p in presets if p["id"] == preset)["payload"]
        assert "contorno_short" in gravado.get("palco", {})
    finally:
        _pedir(f"{api}/presets/layout/{preset}", "DELETE")


def test_o_corte_que_nao_se_le_avisa_e_deixa_tentar_de_novo(
    pagina: Page,  # noqa: F811
    api: str,  # noqa: F811
) -> None:
    novo = {"nome": "Espera", "tipo": "palco_short", "payload": {"palco": {"contorno_short": 7}}}
    preset = _pedir(f"{api}/presets/layout", "POST", novo)["id"]
    do_corte = re.compile(rf"/api/cortes/{FIRE}$")
    pagina.route(do_corte, lambda rota: rota.fulfill(status=500, json={"detail": "ocupado"}))
    try:
        pagina.goto(TELAS["fire"])
        _abrir_o_palco(pagina)
        linha = pagina.get_by_role("listitem").filter(has_text="Espera")
        regravar = linha.get_by_role("button", name="regravar")
        expect(pagina.get_by_text("Não consegui ler o palco deste corte.")).to_be_visible()
        expect(regravar).to_be_disabled()

        pagina.unroute(do_corte)
        pagina.get_by_role("button", name="Tentar de novo").click()
        expect(regravar).to_be_enabled()
        expect(pagina.locator("#palco-contorno")).to_be_visible()
    finally:
        _pedir(f"{api}/presets/layout/{preset}", "DELETE")
