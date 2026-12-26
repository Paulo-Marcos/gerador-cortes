"""RN-56: a live com a webcam atrasada do começo ao fim, do aviso à resposta, no navegador.

A medida é simulada na resposta: o canal inventado não tem vídeo que se meça. A conta está
em `tests/services/test_webcam_atrasada_a_live_toda.py`.
"""

# As fixtures da suíte: o parâmetro que pede uma tem o nome dela.
# ruff: noqa: F401, F811

from __future__ import annotations

import re

from playwright.sync_api import Page, Route, expect

from e2e.dados import FIRE, LIVE, TEMA
from e2e.test_telas import TELAS, _abrir, _vigiar, api, app, navegador, pagina

_AVISO = "A webcam parece fora da voz"


def _com_a_webcam_atrasada(pagina: Page, api: str) -> None:
    def sincronia(rota: Route) -> None:
        resposta = rota.fetch()
        atrasada = {"inicio_seg": 0, "fim_seg": 3600, "atraso_ms": 700, "ja_corrige_ms": 0}
        dados = {**resposta.json(), "medida": "medida", "automaticas": []}
        rota.fulfill(response=resposta, json={**dados, "webcam_atrasada": [atrasada]})

    pagina.route(f"{api}/sincronia-por-parte/*", sincronia)


def test_o_operador_ajusta_ou_deixa_e_remover_a_parte_traz_o_aviso_de_volta(
    pagina: Page, api: str
) -> None:
    erros = _vigiar(pagina)
    _com_a_webcam_atrasada(pagina, api)
    _abrir(pagina, TELAS["editor"])
    aviso = pagina.get_by_role("note").filter(has_text=_AVISO)
    remover = pagina.get_by_role("button", name=re.compile("^Remover a parte de"))
    expect(aviso).to_contain_text("cerca de 0,7 s atrasada")

    pagina.get_by_role("button", name="Ajustar a webcam").click()
    expect(aviso).to_have_count(0)
    # A parte já nasce aberta, para conferir de ouvido e afinar.
    expect(pagina.get_by_label("Ajuste desta parte, em ms")).to_have_value("700")

    remover.click()
    pagina.get_by_role("button", name="Deixar como está").click()
    expect(aviso).to_have_count(0)
    expect(pagina.get_by_label("Partes ajustadas à mão")).to_contain_text("como está na live")

    remover.click()
    expect(aviso).to_be_visible()
    pagina.unroute_all(behavior="wait")
    assert erros == []


def test_em_cortes_da_live_o_video_montado_avisa_e_leva_ao_corte(pagina: Page, api: str) -> None:
    def projeto(rota: Route) -> None:
        resposta = rota.fetch()
        montado = {"tema_id": TEMA, "sem_correcao": []}
        rota.fulfill(response=resposta, json={**resposta.json(), "video_montado": montado})

    _com_a_webcam_atrasada(pagina, api)
    _abrir(pagina, TELAS["cortes-da-live"])
    # Na live comum quem avisa é o corte: a tela dos cortes não muda.
    expect(pagina.get_by_text(_AVISO)).to_have_count(0)

    pagina.route(f"{api}/projetos/{LIVE}", projeto)
    _abrir(pagina, TELAS["cortes-da-live"])
    expect(pagina.get_by_text(_AVISO).first).to_be_visible()
    pagina.locator(f'a[href="/projetos/{LIVE}/cortes/{FIRE}"]', has_text="Ajustar no corte").click()
    expect(pagina.get_by_role("button", name="Ajustar a webcam")).to_be_visible()
    pagina.unroute_all(behavior="wait")
