"""O editor do preset de palco e a legenda arrastada, no app de verdade."""

from __future__ import annotations

from playwright.sync_api import Page, expect

from e2e.dados import FIRE
from e2e.test_padroes_do_corte import (  # noqa: F401 — `padrao` é fixture
    _abrir_o_palco,
    _abrir_o_trecho,
    _arrastar,
    _arrastar_e_gravar,
    _pedir,
    padrao,
)
from e2e.test_telas import api, app, navegador, pagina  # noqa: F401 — as fixtures da suíte


def test_desfazer_a_legenda_arrastada_diz_legenda(
    pagina: Page,  # noqa: F811
    padrao: str,  # noqa: F811
) -> None:
    _abrir_o_trecho(pagina)
    _arrastar_e_gravar(pagina, _abrir_o_palco(pagina))
    pagina.keyboard.press("Escape")
    expect(pagina.get_by_role("dialog")).to_have_count(0)
    expect(pagina.get_by_title("Desfazer a legenda")).to_have_count(1)


def test_o_lugar_arrastado_no_editor_do_preset_chega_ao_corte(
    pagina: Page,  # noqa: F811
    api: str,  # noqa: F811
    padrao: str,  # noqa: F811
) -> None:
    _abrir_o_trecho(pagina)
    pagina.get_by_role("button", name="Editar o palco padrão").click()
    editor = pagina.get_by_role("dialog")
    expect(editor.get_by_label("Preset do canal de onde saem os recortes")).to_have_count(0)
    legenda = editor.locator(".cursor-grab")
    legenda.scroll_into_view_if_needed()
    _arrastar(pagina, legenda, -40)
    expect(editor).to_contain_text("Este preset já tem lugar próprio.")
    editor.get_by_label("usar como palco padrão deste corte").uncheck()
    editor.get_by_role("button", name="Salvar alterações").click()
    expect(editor).to_have_count(0)
    presets = _pedir(f"{api}/presets/layout?tipo=palco_short")
    payload = next(p for p in presets if p["id"] == padrao)["payload"]
    assert payload["legenda_y"] > 0
    assert _pedir(f"{api}/shorts/short-sugerido/palco")["legenda_y"] == payload["legenda_y"]
    assert _pedir(f"{api}/shorts/corte/{FIRE}/palco-padrao")["palco_padrao"] == padrao
