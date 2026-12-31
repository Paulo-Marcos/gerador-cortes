"""A prévia "como vai sair" enquanto o operador edita: ela chega, fica, e quando não há, diz por quê.

Montar o palco olha o vídeo para achar o rosto (RN-62) e pode levar mais que o intervalo entre
dois ajustes. Cada gravação cancelava essa leitura: sem parar de editar, a prévia não chegava.
E num palco sem janela marcada ela sumia calada, com o botão Palco junto.
"""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import Page, expect

from e2e.dados import FIRE
from e2e.test_padroes_do_corte import _TRECHO, _abrir_o_trecho, _pedir, padrao  # noqa: F401
from e2e.test_telas import api, app, navegador, pagina  # noqa: F401 — as fixtures da suíte

_OUTRO = "short-aprovado"
_DEMORA_MS = 2000
_ENTRE_AJUSTES_MS = 600
_AJUSTES = 6
_AZUL = "#3b82f6"

# A espera é no navegador: na rota do Playwright, um pedido parado seguraria os outros.
_PALCO_LENTO = f"""(() => {{
  const buscar = window.fetch;
  window.fetch = async (pedido, opcoes) => {{
    if (/\\/shorts\\/[^/]+\\/palco$/.test(String(pedido.url || pedido))) {{
      await new Promise((r) => setTimeout(r, {_DEMORA_MS}));
    }}
    return buscar(pedido, opcoes);
  }};
}})()"""


@pytest.fixture
def bordas(api: str):  # noqa: F811
    """O trecho que o teste edita volta às bordas de antes: o banco é da suíte inteira."""
    trechos = _pedir(f"{api}/shorts/corte/{FIRE}")["shorts"]
    antes = next(t for t in trechos if t["id"] == _OUTRO)["inicio_seg"]
    yield antes
    _pedir(f"{api}/shorts/{_OUTRO}", "PATCH", {"inicio_seg": antes})


def test_a_previa_chega_mesmo_com_o_operador_editando_sem_parar(
    pagina: Page,  # noqa: F811
    padrao: str,  # noqa: F811
    bordas: float,
) -> None:
    pagina.add_init_script(_PALCO_LENTO)
    _abrir_o_trecho(pagina)
    previa = pagina.get_by_text("como vai sair", exact=True)
    expect(previa).to_be_visible()

    pagina.get_by_text("Short aprovado").first.click()
    pagina.get_by_role("button", name="ajustar").nth(1).click()
    video = pagina.locator("video").first
    for passo in range(_AJUSTES):
        video.evaluate("(v, t) => { v.currentTime = t }", bordas + 1 + passo / 10)
        pagina.wait_for_timeout(_ENTRE_AJUSTES_MS / 2)
        with pagina.expect_response(lambda r: r.request.method == "PATCH"):
            pagina.get_by_role("button", name="início aqui").first.click()
        pagina.wait_for_timeout(_ENTRE_AJUSTES_MS / 2)
    # Sem `expect`, que esperaria: a edição mal parou, e a prévia já tem de estar aqui.
    assert previa.is_visible()


@pytest.fixture
def so_legenda(api: str):  # noqa: F811
    """O corte com um palco padrão que só decide a legenda: nenhuma janela marcada."""
    novo = {"nome": "Só legenda", "tipo": "palco_short", "payload": {"legenda_cor": _AZUL}}
    preset = _pedir(f"{api}/presets/layout", "POST", novo)["id"]
    _pedir(f"{api}/shorts/corte/{FIRE}/palco-padrao", "PUT", {"preset_id": preset})
    yield preset
    _pedir(f"{api}/shorts/corte/{FIRE}/palco-padrao", "PUT", {"preset_id": ""})
    _pedir(f"{api}/presets/layout/{preset}", "DELETE")


def test_palco_sem_janela_diz_o_que_falta_e_leva_ao_conserto(
    pagina: Page,  # noqa: F811
    api: str,  # noqa: F811
    so_legenda: str,
) -> None:
    _abrir_o_trecho(pagina)
    aviso = pagina.get_by_text(re.compile("O palco “Só legenda” não tem janela marcada"))
    expect(aviso).to_be_visible()
    caixa, janela = aviso.bounding_box(), pagina.viewport_size
    assert caixa and janela
    assert caixa["x"] + caixa["width"] <= janela["width"]

    pagina.get_by_role("button", name="Marcar no palco do corte").click()
    editor = pagina.get_by_role("dialog")
    expect(editor).to_contain_text("Editar o palco")

    # Salvar sem marcar avisa, e desistir deixa o preset como estava.
    perguntas: list[str] = []
    pagina.once("dialog", lambda d: (perguntas.append(d.message), d.dismiss()))
    editor.get_by_role("button", name="Salvar alterações").click()
    assert "não tem janela marcada" in perguntas[0]
    expect(editor).to_be_visible()

    # Escolher o arranjo já marca a pessoa: salvo, a prévia volta à tela.
    editor.get_by_role("button", name=re.compile("Pessoa em janela")).click()
    expect(editor.get_by_role("button", name="mais perto")).to_be_visible()
    editor.get_by_role("button", name="Salvar alterações").click()
    expect(editor).to_have_count(0)
    expect(pagina.get_by_text("como vai sair", exact=True)).to_be_visible()
    expect(aviso).to_have_count(0)
    assert _pedir(f"{api}/shorts/{_TRECHO}/palco")["regioes"]["pessoa"]


def test_trocar_o_arranjo_nao_apaga_a_previa_nem_tira_a_legenda_do_lugar(
    pagina: Page,  # noqa: F811
    api: str,  # noqa: F811
    padrao: str,  # noqa: F811
) -> None:
    pagina.add_init_script(_PALCO_LENTO)
    _abrir_o_trecho(pagina)
    expect(pagina.get_by_text("como vai sair", exact=True)).to_be_visible()
    pagina.get_by_role("button", name="ajustar").first.click()
    pagina.get_by_role("button", name="Definir palco").click()
    editor = pagina.get_by_role("dialog")
    legenda = editor.locator(".cursor-grab")
    legenda.scroll_into_view_if_needed()
    # O editor abre com uma animação que o desloca: medida no meio dela, a legenda está fora do lugar.
    editor.evaluate("e => Promise.all(e.getAnimations().map((a) => a.finished))")
    antes = legenda.bounding_box()
    try:
        with pagina.expect_response(lambda r: r.request.method == "PATCH"):
            editor.get_by_role("button", name=re.compile("Pessoa em janela")).click()
        # Na página e no modal: a prévia anterior segue, dizendo que a nova está a caminho.
        expect(pagina.get_by_text("montando o palco novo…")).to_have_count(2)
        durante = legenda.bounding_box()
        assert antes and durante
        assert abs(antes["y"] - durante["y"]) <= 2  # noqa: PLR2004
        assert abs(antes["width"] - durante["width"]) <= 2  # noqa: PLR2004
        expect(pagina.get_by_text("montando o palco novo…")).to_have_count(0)
    finally:
        _pedir(f"{api}/shorts/{_TRECHO}", "PATCH", {"arranjo_palco": "", "ajustes_palco": {}})
