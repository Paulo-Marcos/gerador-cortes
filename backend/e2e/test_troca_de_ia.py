"""RN-90: a opção de desligar a troca e o aviso de quem fez, no app inteiro.

O aviso é simulado na leitura: trocar de verdade pediria uma IA no limite.
"""

# As fixtures da suíte: o parâmetro que pede uma tem o nome dela.
# ruff: noqa: F401, F811

from __future__ import annotations

from playwright.sync_api import Page, Route, expect

from e2e.test_telas import TELAS, _abrir, _vigiar, api, app, navegador, pagina

_OPCAO = "Passar para a outra IA quando a escolhida parar"
_AVISO = "O Claude está no limite; o Gemini fez: Cenas (2)."


def test_desligar_a_troca_fica_gravado_e_da_para_religar(pagina: Page) -> None:
    erros = _vigiar(pagina)
    opcao = pagina.get_by_role("switch", name=_OPCAO)
    for ligada in (False, True):
        _abrir(pagina, "/canais?aba=aplicacao")
        expect(opcao).to_be_checked(checked=not ligada)
        with pagina.expect_response(lambda r: r.request.method == "PUT" and r.ok):
            opcao.click()
        _abrir(pagina, "/canais?aba=aplicacao")
        expect(opcao).to_be_checked(checked=ligada)
    assert erros == []


def test_o_aviso_de_quem_fez_fica_ate_o_entendi(pagina: Page, api: str) -> None:
    def trocas(rota: Route) -> None:
        if rota.request.method == "GET":
            rota.fulfill(json={"avisos": [_AVISO]})
        else:
            rota.continue_()

    pagina.route(f"{api}/fila-de-ia/trocas", trocas)
    _abrir(pagina, TELAS["pos"])
    aviso = pagina.get_by_role("status").filter(has_text=_AVISO)
    expect(aviso).to_be_visible()

    with pagina.expect_response(lambda r: r.request.method == "DELETE" and r.ok):
        aviso.get_by_role("button", name="Entendi").click()
    expect(aviso).to_have_count(0)
    pagina.unroute_all(behavior="wait")
