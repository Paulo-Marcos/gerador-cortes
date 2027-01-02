"""O resumo da live na tela dela (RN-93), com a resposta da rota simulada: a suíte não tem IA."""

from __future__ import annotations

from playwright.sync_api import Page, Route, expect

from e2e.dados import TEMA
from e2e.sondas import rolagem_indevida
from e2e.test_telas import (  # noqa: F401 — `api`, `app`, `navegador` e `pagina` são as fixtures da suíte
    TELAS,
    _abrir,
    _vigiar,
    api,
    app,
    navegador,
    pagina,
)

_LIDO = {
    "gerando": False,
    "falha": "",
    "impedimento": "",
    "resumos": [],
    "duracao_min": 8,
    "duracao_max": 12,
    "menor_duracao": 2,
    "maior_duracao": 60,
}
_PRONTO = {"tema_id": TEMA, "tema": "Resumo: Live inventada", "passagens": 7}


def test_pedir_acompanhar_e_abrir_o_resumo(pagina: Page) -> None:  # noqa: F811
    erros = _vigiar(pagina)
    lido = dict(_LIDO)
    pedidos: list[dict] = []

    def rota(r: Route) -> None:
        if r.request.method == "POST":
            pedidos.append(r.request.post_data_json)
            lido["gerando"] = True
            r.fulfill(status=202, json={"message": "ok"})
        else:
            r.fulfill(json=lido)

    pagina.route("**/api/projetos/*/resumo-da-live", rota)
    _abrir(pagina, TELAS["cortes-da-live"])
    # A tela redesenha enquanto as leituras chegam, e a faixa tem de continuar uma só.
    pagina.reload()
    expect(pagina.get_by_role("region", name="Mapa da live")).to_be_visible()
    expect(pagina.get_by_role("region", name="Resumo da live")).to_have_count(1)
    pagina.get_by_role("button", name="Montar resumo").click()
    dialogo = pagina.get_by_role("dialog", name="Montar resumo da live")
    dialogo.get_by_label("Máximo, em minutos").fill("15")
    dialogo.get_by_role("button", name="Montar resumo").click()
    expect(dialogo).to_have_count(0)
    expect(pagina.get_by_text("Montando o resumo da live")).to_be_visible()
    assert pedidos == [{"duracao_min": 8, "duracao_max": 15}]

    # O roteiro sai no backend: a tela descobre sozinha, sem recarregar.
    lido.update(gerando=False, resumos=[_PRONTO])
    abrir = pagina.get_by_role("link", name="Abrir Resumo: Live inventada · 7 passagens")
    expect(abrir).to_be_visible(timeout=10_000)
    assert rolagem_indevida(pagina) == []
    assert erros == []
    abrir.click()
    pagina.wait_for_url(f"**{TELAS['montar-video']}")
