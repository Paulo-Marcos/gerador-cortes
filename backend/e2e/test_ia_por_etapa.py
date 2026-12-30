"""RN-89: a IA escolhida em Configurações chega ao botão da outra tela, no app inteiro."""

# As fixtures da suíte: o parâmetro que pede uma tem o nome dela.
# ruff: noqa: F401, F811

from __future__ import annotations

import re

from playwright.sync_api import Locator, Page, expect

from e2e.test_telas import TELAS, _abrir, _vigiar, api, app, navegador, pagina

_DESTACADA = re.compile("a escolhida para esta etapa")


def _botao_da_pos(pagina: Page, ia: str) -> Locator:
    return pagina.get_by_role("button", name=f"Gerar cenas com o {ia}").first


def test_escolher_o_gemini_nas_cenas_destaca_ele_na_pos_e_da_para_voltar(pagina: Page) -> None:
    erros = _vigiar(pagina)
    _abrir(pagina, "/canais?aba=aplicacao")
    cenas = pagina.get_by_role("radiogroup", name="IA da etapa Cenas", exact=True)

    with pagina.expect_response(lambda r: r.request.method == "PUT" and r.ok):
        cenas.get_by_role("radio", name="Gemini").click()
    _abrir(pagina, "/canais?aba=aplicacao")
    expect(cenas.get_by_role("radio", name="Gemini")).to_be_checked()

    _abrir(pagina, TELAS["pos"])
    expect(_botao_da_pos(pagina, "Gemini")).to_have_attribute("title", _DESTACADA)
    expect(_botao_da_pos(pagina, "Claude")).not_to_have_attribute("title", _DESTACADA)

    _abrir(pagina, "/canais?aba=aplicacao")
    with pagina.expect_response(lambda r: r.request.method == "PUT" and r.ok):
        pagina.get_by_role("button", name="Voltar ao de fábrica").click()
    expect(cenas.get_by_role("radio", name="Claude")).to_be_checked()
    assert erros == []


def test_a_escolha_mudada_noutra_aba_vale_na_proxima_tela_sem_recarregar(
    pagina: Page, api: str
) -> None:
    escolhas = f"{api}/editorial-skills/ias-por-etapa"
    _abrir(pagina, TELAS["pos"])
    expect(_botao_da_pos(pagina, "Claude")).to_have_attribute("title", _DESTACADA)
    pagina.locator('a[href="/shorts"]').first.click()
    expect(_botao_da_pos(pagina, "Claude")).to_have_count(0)

    assert pagina.request.put(escolhas, data={"escolhas": {"cenas": "gemini"}}).ok
    pagina.go_back()

    expect(_botao_da_pos(pagina, "Gemini")).to_have_attribute("title", _DESTACADA)
    assert pagina.request.put(escolhas, data={"escolhas": {"cenas": ""}}).ok
