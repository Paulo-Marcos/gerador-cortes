"""RN-81: apagado o preset que o corte herda, uma leitura que falha não deixa o palco antigo editável."""

from __future__ import annotations

from playwright.sync_api import Page, expect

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


def test_a_leitura_que_falha_tira_o_palco_apagado_da_tela(
    pagina: Page,  # noqa: F811
    api: str,  # noqa: F811
) -> None:
    recortes = {"pessoa": {"x": 0, "y": 0, "w": 320, "h": 360}}
    ids = {}
    for nome in ("Sete", "Outro"):
        payload = {"recortes": recortes, "palco": {"contorno_short": 7}}
        novo = {"nome": nome, "tipo": "palco_short", "payload": payload}
        ids[nome] = _pedir(f"{api}/presets/layout", "POST", novo)["id"]
    projeto = _pedir(f"{api}/cortes/{FIRE}")["projeto_id"]
    _pedir(f"{api}/presets/palco/padrao-da-live/{projeto}", "PUT", {"preset_id": ids["Sete"]})
    try:
        _abrir(pagina, TELAS["fire"])
        _abrir_o_palco(pagina)
        contorno = pagina.locator("#palco-contorno")
        expect(contorno).to_have_value("7")
        regravar = pagina.get_by_role("button", name="regravar")
        expect(regravar.first).to_be_enabled()

        pagina.on("dialog", lambda d: d.accept())
        pagina.route("**/palco/do-escopo?**", lambda rota: rota.abort())
        pagina.get_by_role("button", name="Apagar Sete").click()
        expect(contorno).to_have_count(0)
        expect(pagina.get_by_text("Não consegui ler o palco deste corte.")).to_be_visible()
        # Guardar agora faria um preset sem o nome, o @ e o contorno; aplicar não os traria.
        aplicar = pagina.get_by_role("button", name="aplicar", exact=True)
        expect(regravar.first).to_be_disabled()
        expect(aplicar.first).to_be_disabled()

        pagina.unroute("**/palco/do-escopo?**")
        pagina.get_by_role("button", name="Tentar de novo").click()
        expect(contorno).to_be_visible()
        expect(contorno).not_to_have_value("7")
        expect(regravar.first).to_be_enabled()
        expect(aplicar.first).to_be_enabled()
        pagina.wait_for_timeout(1200)  # a folga da gravação automática
        assert _pedir(f"{api}/shorts/corte/{FIRE}/palco-padrao")["ajustes_do_corte"] is False
    finally:
        _pedir(f"{api}/presets/layout/{ids['Outro']}", "DELETE")


def test_o_editor_do_preset_nao_salva_sem_ter_lido_o_palco(
    pagina: Page,  # noqa: F811
    api: str,  # noqa: F811
) -> None:
    payload = {"palco": {"contorno_short": 7}}
    novo = {"nome": "Lápis", "tipo": "palco_short", "payload": payload}
    preset = _pedir(f"{api}/presets/layout", "POST", novo)["id"]
    _pedir(f"{api}/presets/palco/padrao-do-canal", "PUT", {"preset_id": preset})
    try:
        pagina.route("**/palco/do-escopo?**", lambda rota: rota.abort())
        _abrir(pagina, TELAS["fire"])
        pagina.get_by_role("button", name="Editar o palco padrão").click()
        editor = pagina.get_by_role("dialog")
        expect(editor.get_by_text("Não consegui ler o palco deste corte.")).to_be_visible()
        salvar = editor.get_by_role("button", name="Salvar alterações")
        expect(salvar).to_be_disabled()
        pagina.unroute("**/palco/do-escopo?**")
        editor.get_by_role("button", name="Tentar de novo").click()
        expect(salvar).to_be_enabled()
        expect(editor.locator("#palco-contorno")).to_have_value("7")
    finally:
        _pedir(f"{api}/presets/layout/{preset}", "DELETE")
