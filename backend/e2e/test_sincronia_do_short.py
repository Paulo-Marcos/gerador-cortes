"""RN-88: a sincronia do short na tela do Fire, da frase à prévia e ao ajuste à mão.

A medida da live é simulada na primeira leitura: o canal inventado não tem vídeo que se meça.
O ajuste à mão vai ao backend de verdade.
"""

# As fixtures da suíte: o parâmetro que pede uma tem o nome dela.
# ruff: noqa: F401, F811

from __future__ import annotations

from playwright.sync_api import Page, Route, expect

from e2e.dados import FIRE
from e2e.test_padroes_do_corte import _abrir_o_trecho, padrao
from e2e.test_telas import _vigiar, api, app, navegador, pagina

_ATRASO_MS = 700
# Quanto a imagem da prévia está à frente do vídeo que toca, com os dois parados.
_ADIANTADA = """() => {
    const [bruto, segundo] = document.querySelectorAll('video');
    if (segundo?.style.visibility !== 'visible' || segundo.seeking) return null;
    return Math.round((segundo.currentTime - bruto.currentTime) * 1000);
}"""


def _com_a_live_atrasada(pagina: Page, api: str) -> None:
    def sincronia(rota: Route) -> None:
        if rota.request.method != "GET":
            rota.fallback()
            return
        resposta = rota.fetch()
        pedaco = {"inicio_seg": 0, "fim_seg": 3600, "atraso_ms": _ATRASO_MS}
        automatico = {"situacao": "corrige", "atraso_ms": _ATRASO_MS, "pedacos": [pedaco]}
        rota.fulfill(response=resposta, json={**resposta.json(), "automatico": automatico})

    pagina.route(f"{api}/shorts/*/sincronia", sincronia)


def _esperar_adiantada(pagina: Page, ms: int) -> None:
    pagina.wait_for_function(f"() => Math.abs(({_ADIANTADA})() - {ms}) <= 10", timeout=10_000)


def test_o_automatico_aparece_na_previa_e_o_manual_vence(app: str, api: str, pagina: Page) -> None:
    erros = _vigiar(pagina)
    _com_a_live_atrasada(pagina, api)
    pagina.goto(f"{app}/shorts/{FIRE}")
    faixa = pagina.get_by_role("region", name="Sincronia da boca com a voz")
    expect(faixa).to_contain_text("a boca aparece cerca de 0,7 s depois da voz")
    pagina.get_by_role("button", name="início ·").click()
    _esperar_adiantada(pagina, _ATRASO_MS)

    faixa.get_by_role("button", name="Acertar à mão").click()
    faixa.get_by_role("button", name="Atrasar a imagem 100 ms").click()
    expect(faixa).to_contain_text("À mão: corrige a boca que aparece 600 ms depois da voz")
    _esperar_adiantada(pagina, 600)

    pagina.reload()
    expect(faixa).to_contain_text("À mão: corrige a boca que aparece 600 ms depois da voz")

    faixa.get_by_role("button", name="Acertar à mão").click()
    faixa.get_by_role("button", name="Deixar como está").click()
    expect(faixa).to_contain_text("Por escolha sua, o short sai como o bruto.")
    expect(pagina.locator("video[data-previa-da-parte]")).to_have_count(0)

    faixa.get_by_role("button", name="Voltar ao automático").click()
    expect(faixa).to_contain_text("Automático:")
    # A leitura periódica pode estar em voo quando a página fecha.
    pagina.unroute_all(behavior="ignoreErrors")
    assert not erros


# Quantas vezes o palco desenhou o segundo vídeo, e a que distância do bruto ele estava.
_CONTAR_NO_PALCO = """(() => {
    const desenhar = CanvasRenderingContext2D.prototype.drawImage;
    window.coladas = 0;
    CanvasRenderingContext2D.prototype.drawImage = function (fonte, ...onde) {
        if (fonte.dataset?.previaDaParte !== undefined) window.coladas += 1;
        return desenhar.call(this, fonte, ...onde);
    };
})()"""


def test_o_palco_tambem_mostra_a_imagem_no_tempo(api: str, pagina: Page, padrao: str) -> None:
    pagina.add_init_script(_CONTAR_NO_PALCO)
    _com_a_live_atrasada(pagina, api)
    _abrir_o_trecho(pagina)
    expect(pagina.get_by_text("como vai sair", exact=True)).to_be_visible()
    pagina.get_by_role("button", name="início ·").click()
    _esperar_adiantada(pagina, _ATRASO_MS)
    pagina.wait_for_function("window.coladas > 0")

    faixa = pagina.get_by_role("region", name="Sincronia da boca com a voz")
    faixa.get_by_role("button", name="Acertar à mão").click()
    faixa.get_by_role("button", name="Deixar como está").click()
    expect(pagina.locator("video[data-previa-da-parte]")).to_have_count(0)
    parou = pagina.evaluate("window.coladas")
    pagina.wait_for_timeout(300)
    assert pagina.evaluate("window.coladas") == parou
    faixa.get_by_role("button", name="Voltar ao automático").click()
    expect(faixa).to_contain_text("Automático:")
    pagina.unroute_all(behavior="ignoreErrors")
