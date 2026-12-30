"""RN-56: o que o app corrigiu na webcam sozinho, do aviso na fase 1 ao resultado na Pós.

As respostas são simuladas: o canal inventado não tem vídeo que se meça. A conta está em
`tests/services/test_correcao_automatica_do_bruto_rn56.py` e `test_conferencia_do_bruto_rn56.py`.
"""

# As fixtures da suíte: o parâmetro que pede uma tem o nome dela.
# ruff: noqa: F401, F811

from __future__ import annotations

import re

from playwright.sync_api import Page, Route, expect

from e2e.test_telas import TELAS, _abrir, _vigiar, api, app, navegador, pagina

_LINHA = '[data-parte="correcao-do-bruto"]'


def _responder_a_conferencia(pagina: Page, api: str, **muda) -> dict:
    """A conferência que a Pós vai ler; o teste muda o dicionário devolvido no caminho."""
    resposta = {
        "situacao": "fora",
        "aplicado_ms": 700,
        "sobra_ms": 300,
        "trecho_seg": 2.0,
        "trecho_na_live_seg": 62.0,
        "visto": False,
        "interrompida": False,
    } | muda

    def visto(rota: Route) -> None:
        resposta["visto"] = True
        rota.fulfill(json=resposta)

    pagina.route(
        re.compile(f"{re.escape(api)}/sincronia-por-parte/[^/]+/conferencia$"),
        lambda rota: rota.fulfill(json=resposta),
    )
    pagina.route(f"{api}/sincronia-por-parte/*/conferencia/visto", visto)
    return resposta


def test_a_pos_espera_a_conferencia_e_mostra_o_resultado_sozinha(pagina: Page, api: str) -> None:
    erros = _vigiar(pagina)
    resposta = _responder_a_conferencia(pagina, api, situacao="conferindo", sobra_ms=0)
    _abrir(pagina, TELAS["pos"])
    linha = pagina.locator(_LINHA)
    expect(linha).to_contain_text("Corrigi a webcam em cerca de 0,7 s. Conferindo o bruto…")
    resposta["situacao"] = "nao_deu"
    expect(linha).to_contain_text("Não deu para conferir", timeout=15_000)
    pagina.unroute_all(behavior="ignoreErrors")
    assert erros == []


def test_tocar_o_trecho_conta_como_conferido_e_some_so_na_volta(pagina: Page, api: str) -> None:
    resposta = _responder_a_conferencia(pagina, api)
    _abrir(pagina, TELAS["pos"])
    linha = pagina.locator(_LINHA)
    expect(linha).to_contain_text("mas ainda parece cerca de 0,3 s fora.")

    with pagina.expect_response("**/conferencia/visto"):
        linha.get_by_role("button", name="Tocar um trecho com fala").click()
    assert resposta["visto"] is True
    # Ele ainda está ouvindo: é agora que decide se acerta.
    expect(linha.get_by_role("link", name="Acertar à mão")).to_be_visible()

    _abrir(pagina, TELAS["pos"])
    expect(linha).to_have_count(0)
    pagina.unroute_all(behavior="ignoreErrors")


def test_acertar_a_mao_abre_a_fase_1_na_pergunta_do_som(pagina: Page, api: str) -> None:
    _responder_a_conferencia(pagina, api)
    _abrir(pagina, TELAS["pos"])
    pagina.locator(_LINHA).get_by_role("link", name="Acertar à mão").click()
    expect(pagina).to_have_url(re.compile(r"fase=1&ponto=62&pergunta=som"))
    expect(pagina.get_by_label("Pergunta sobre o som")).to_be_in_viewport()
    pagina.unroute_all(behavior="ignoreErrors")


def test_a_fase_1_diz_o_que_o_app_vai_corrigir_e_ajustar_antes_vence(
    pagina: Page, api: str
) -> None:
    def sincronia(rota: Route) -> None:
        resposta = rota.fetch()
        pedaco = {"inicio_seg": 0, "fim_seg": 3600, "atraso_ms": 700}
        dados = {
            "medida": "medida",
            "automaticas": [],
            "webcam_atrasada": [{**pedaco, "ja_corrige_ms": 0}],
            "proximo_bruto": [pedaco],
            "bruto_corrigido": False,
        }
        rota.fulfill(response=resposta, json={**resposta.json(), **dados})

    pagina.route(re.compile(f"{re.escape(api)}/sincronia-por-parte/[^/]+$"), sincronia)
    _abrir(pagina, TELAS["editor"])
    aviso = pagina.get_by_role("note").filter(has_text="A webcam parece cerca de 0,7 s")
    expect(aviso).to_contain_text("o app corrige.")
    aviso.get_by_role("button", name="Ajustar antes").click()
    expect(aviso).to_have_count(0)
    expect(pagina.get_by_label("Ajuste desta parte, em ms")).to_have_value("700")
    pagina.unroute_all(behavior="ignoreErrors")
