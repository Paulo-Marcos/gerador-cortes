"""RN-69: do roteiro ao vídeo montado, no navegador.

O canal inventado não tem vídeo comprido o bastante para as passagens, então a montagem é
simulada nas respostas. Quem monta de verdade é `tests/routers/test_gerar_o_video_da_montagem.py`.
"""

# As fixtures da suíte: o parâmetro que pede uma tem o nome dela.
# ruff: noqa: F401, F811

from __future__ import annotations

import re

from playwright.sync_api import Page, Route, expect

from e2e.dados import LIVE, LIVE_VAZIA, TEMA
from e2e.test_telas import TELAS, _abrir, _vigiar, api, app, navegador, pagina


def test_gerar_acompanha_ate_o_video_e_ele_nao_se_analisa(pagina: Page, api: str) -> None:
    erros = _vigiar(pagina)
    situacoes: list[str] = []
    pedidos: list[str] = []

    def montagem(rota: Route) -> None:
        resposta = rota.fetch()
        dados = resposta.json()
        dados["sem_video"] = []
        if situacoes:
            dados["video"] = {
                "projeto_id": LIVE_VAZIA,
                "situacao": situacoes.pop(0) if len(situacoes) > 1 else situacoes[0],
                "motivo": "",
                "do_roteiro_atual": True,
                "progresso": 30,
                "passo": "Montando o vídeo",
            }
        rota.fulfill(response=resposta, json=dados)

    def gerar(rota: Route) -> None:
        pedidos.append(rota.request.method)
        situacoes.extend(["montando", "montando", "pronto"])
        rota.fulfill(json={"projeto_id": LIVE_VAZIA, "ja_existia": False})

    def projeto(rota: Route) -> None:
        resposta = rota.fetch()
        montado = {"tema_id": TEMA, "sem_correcao": ["montada-abre"]}
        rota.fulfill(response=resposta, json={**resposta.json(), "video_montado": montado})

    pagina.route(f"{api}/montagens/{TEMA}", montagem)
    pagina.route(f"{api}/montagens/{TEMA}/gerar", gerar)
    pagina.route(f"{api}/projetos/{LIVE_VAZIA}", projeto)

    _abrir(pagina, TELAS["montar-video"])
    pagina.get_by_role("button", name="Gerar vídeo").click()
    expect(pagina.get_by_text("Montando o vídeo… 30%")).to_be_visible()
    expect(pagina.get_by_role("button", name=re.compile("^Gerar"))).to_have_count(0)
    abrir = pagina.get_by_role("link", name="Abrir o vídeo")
    expect(abrir).to_be_visible(timeout=15_000)
    assert pedidos == ["POST"]

    abrir.click()
    expect(pagina).to_have_url(re.compile(f"/projetos/{LIVE_VAZIA}$"))
    expect(pagina.get_by_text("A descrição sai sem o crédito delas")).to_be_visible()
    expect(pagina.get_by_text("Em uma passagem não deu para medir a webcam")).to_be_visible()
    expect(pagina.get_by_role("button", name="Analisar com a IA")).to_have_count(0)
    pagina.get_by_role("button", name="Mais", exact=True).click()
    expect(pagina.get_by_role("menuitem", name="Abrir a pasta do projeto")).to_be_visible()
    expect(pagina.get_by_role("menuitem", name="Reanalisar")).to_have_count(0)
    pagina.keyboard.press("Escape")

    pagina.get_by_role("link", name="Ver o roteiro").click()
    expect(pagina).to_have_url(re.compile(f"/temas/{TEMA}/montagem$"))
    pagina.unroute_all(behavior="wait")
    assert erros == []


def test_o_editor_nao_guarda_passagem_do_video_montado_e_metadados_lembra_o_credito(
    pagina: Page, api: str
) -> None:
    guardar = pagina.get_by_role("button", name="Guardar para um tema")
    _abrir(pagina, TELAS["editor"])
    expect(guardar).to_be_visible()

    def projeto(rota: Route) -> None:
        resposta = rota.fetch()
        montado = {"tema_id": TEMA, "sem_correcao": ["montada-abre"]}
        rota.fulfill(response=resposta, json={**resposta.json(), "video_montado": montado})

    pagina.route(f"{api}/projetos/{LIVE}", projeto)
    _abrir(pagina, TELAS["editor"])
    expect(pagina.get_by_role("button", name=re.compile("^Riscar corte"))).to_be_visible()
    expect(guardar).to_have_count(0)

    _abrir(pagina, TELAS["metadados"])
    expect(pagina.get_by_text("A descrição sai sem o crédito delas")).to_be_visible()
    # Conferir a boca é assunto de onde se vê o vídeo.
    expect(pagina.get_by_text("medir a webcam")).to_have_count(0)
    pagina.unroute_all(behavior="wait")
