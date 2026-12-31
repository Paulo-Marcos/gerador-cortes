"""RN-56: a Pós diz o que o app concluiu da sincronia de todo bruto, e o resultado não some.

O bruto do canal inventado não tem registro: é o bruto antigo, e o parecer dele vem do backend
de verdade. Nos outros casos a resposta é simulada, porque não há vídeo que se meça. A conta está
em `tests/services/test_parecer_da_sincronia_rn56.py`.
"""

# As fixtures da suíte: o parâmetro que pede uma tem o nome dela.
# ruff: noqa: F401, F811

from __future__ import annotations

import re

from playwright.sync_api import Page, Route, expect

from e2e.test_correcao_do_bruto import _responder_a_conferencia
from e2e.test_motivo_na_pos import _FAIXA, _POS, com_nota
from e2e.test_telas import TELAS, _abrir, _vigiar, api, app, navegador, pagina

# Com as duas faixas o vídeo encolhe, e ainda tem de dar para ver a boca.
_VIDEO_MINIMO_PX = 150
_CONTAGEM = {"janelas_com_rosto": 20, "janelas_medidas": 30}
_LINHA = '[data-parte="parecer-da-sincronia"]'


def _responder_com_o_parecer(pagina: Page, api: str, **muda) -> dict:
    """O parecer que a Pós vai ler; o teste muda o dicionário devolvido no caminho."""
    resposta = {
        "base": "sem_atraso",
        "atraso_ms": 0,
        "medicao": None,
        "pode_medir": True,
        "curto_para_medir": False,
        "falta_de_sinal": None,
        "trecho_seg": 2.0,
        "trecho_na_live_seg": 902.0,
    } | muda

    def medir(rota: Route) -> None:
        medindo = {"situacao": "conferindo", "sobra_ms": 0, "interrompida": False, **_CONTAGEM}
        resposta.update(medicao=medindo, pode_medir=False)
        rota.fulfill(json=resposta)

    pagina.route(
        re.compile(f"{re.escape(api)}/sincronia-por-parte/[^/]+/parecer$"),
        lambda rota: rota.fulfill(json=resposta),
    )
    pagina.route(f"{api}/sincronia-por-parte/*/parecer/medir", medir)
    return resposta


def test_o_bruto_antigo_diz_algo_sem_refazer(pagina: Page) -> None:
    erros = _vigiar(pagina)
    _abrir(pagina, TELAS["pos"])
    linha = pagina.locator(_LINHA)
    expect(linha).to_contain_text("Este bruto é de antes da correção automática")
    # São 40 s: a medida nunca daria certo, e a tela diz isso em vez de oferecê-la.
    curto = linha.get_by_text("Com menos de 3 minutos, não dá para medir este bruto.")
    expect(curto).to_be_hidden()
    linha.get_by_role("button", name="Conferir a sincronia").click()
    expect(curto).to_be_visible()
    expect(linha.get_by_role("link", name="Acertar à mão")).to_be_visible()
    assert erros == []


def test_medir_este_bruto_mostra_o_resultado_sozinho(pagina: Page, api: str) -> None:
    resposta = _responder_com_o_parecer(pagina, api)
    _abrir(pagina, TELAS["pos"])
    linha = pagina.locator(_LINHA)
    expect(linha).to_contain_text("O bruto em si não foi medido.")
    linha.get_by_role("button", name="Conferir a sincronia").click()
    linha.get_by_role("button", name="Medir este bruto").click()
    expect(linha).to_contain_text("Medindo este bruto…")
    resposta["medicao"] = {
        "situacao": "no_tempo",
        "sobra_ms": 40,
        "interrompida": False,
        **_CONTAGEM,
    }
    expect(linha).to_contain_text("a webcam está no tempo da voz.", timeout=15_000)
    pagina.unroute_all(behavior="ignoreErrors")


def test_o_que_pede_decisao_vem_aberto_e_regerar_confirma_antes(pagina: Page, api: str) -> None:
    _responder_com_o_parecer(pagina, api, base="sem_a_correcao", atraso_ms=700)
    _abrir(pagina, TELAS["pos"])
    linha = pagina.locator(_LINHA)
    expect(linha).to_contain_text("este bruto saiu sem a correção")
    expect(linha.get_by_role("button", name="Conferir a sincronia")).to_have_count(0)
    linha.get_by_role("button", name="Regerar bruto").click()
    expect(pagina.get_by_role("dialog", name="Regerar vídeo bruto")).to_be_visible()
    pagina.unroute_all(behavior="ignoreErrors")


def test_a_correcao_ja_vista_continua_na_linha_discreta(pagina: Page, api: str) -> None:
    _responder_a_conferencia(pagina, api, visto=True)
    medicao = {"situacao": "fora", "sobra_ms": 300, "interrompida": False, **_CONTAGEM}
    _responder_com_o_parecer(
        pagina, api, base="corrigido", atraso_ms=700, medicao=medicao, pode_medir=False
    )
    _abrir(pagina, TELAS["pos"])
    linha = pagina.locator(_LINHA)
    expect(linha).to_contain_text("mas ainda parece cerca de 0,3 s fora.")
    linha.get_by_role("button", name="Conferir a sincronia").click()
    linha.get_by_role("link", name="Acertar à mão").click()
    expect(pagina).to_have_url(re.compile(r"fase=1&ponto=902&pergunta=som"))
    pagina.unroute_all(behavior="ignoreErrors")


_POUCO_ROSTO = {
    "motivo": "pouco_rosto",
    "janelas_com_rosto": 9,
    "janelas_medidas": 160,
    "webcam_da_live_mudou": False,
    "corte_tem_outro_lugar": False,
}


def test_a_live_sem_rosto_no_recorte_leva_ao_layout(pagina: Page, api: str) -> None:
    _responder_com_o_parecer(pagina, api, base="sem_sinal", falta_de_sinal=_POUCO_ROSTO)
    _abrir(pagina, TELAS["pos"])
    linha = pagina.locator(_LINHA)
    expect(linha).to_contain_text("em 9 de 160 trechos medidos")
    aba = pagina.get_by_role("tab", name="Layout")
    expect(aba).to_have_attribute("aria-selected", "false")
    linha.get_by_role("button", name="Conferir o layout").click()
    expect(aba).to_have_attribute("aria-selected", "true")
    pagina.unroute_all(behavior="ignoreErrors")


def test_o_parecer_e_o_motivo_da_nota_cabem_juntos_no_notebook(com_nota: Page, api: str) -> None:
    com_nota.set_viewport_size({"width": 1366, "height": 768})
    _responder_com_o_parecer(com_nota, api, base="sem_sinal", falta_de_sinal=_POUCO_ROSTO)
    _abrir(com_nota, f"{_POS}&nota=nota-1&motivo=0")
    expect(com_nota.locator(_LINHA)).to_contain_text("em 9 de 160 trechos medidos")
    expect(com_nota.locator(_FAIXA)).to_contain_text("Motivo 1 de 2")
    caixas = [
        com_nota.locator(_LINHA).bounding_box(),
        com_nota.locator(_FAIXA).bounding_box(),
        com_nota.get_by_test_id("caixa-da-previa").bounding_box(),
    ]
    parecer, faixa, video = (caixa for caixa in caixas if caixa)
    assert parecer["y"] + parecer["height"] <= faixa["y"]
    assert faixa["y"] + faixa["height"] <= video["y"]
    assert video["height"] >= _VIDEO_MINIMO_PX, video
    com_nota.unroute_all(behavior="ignoreErrors")
