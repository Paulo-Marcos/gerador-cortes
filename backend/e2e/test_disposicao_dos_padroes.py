"""O bloco dos padrões do corte com o servidor lento: o que a tela diz salvo é o que está no banco."""

from __future__ import annotations

import re
from collections.abc import Iterator

import pytest
from playwright.sync_api import Locator, Page, expect

from e2e.dados import FIRE
from e2e.test_padroes_do_corte import _TRECHO, _pedir
from e2e.test_telas import (  # noqa: F401 — `api`, `app`, `navegador` e `pagina` são as fixtures da suíte
    TELAS,
    _abrir,
    _vigiar,
    api,
    app,
    navegador,
    pagina,
)

_APROVADO = "short-aprovado"
# Toda resposta da API chega depois disto: dá tempo de ver o que a tela diz enquanto espera.
_ATRASO_MS = 600
_SERVIDOR_LENTO = f"""
const buscar = window.fetch;
window.fetch = async (...pedido) => {{
  const resposta = await buscar(...pedido);
  await new Promise((pronto) => setTimeout(pronto, {_ATRASO_MS}));
  return resposta;
}};
"""
_RECORTES = {
    "pessoa": {"x": 0, "y": 0, "w": 320, "h": 360},
    "tela": {"x": 320, "y": 0, "w": 320, "h": 360},
}
_PROPRIO = {"legenda_y": 40, "gancho_cor": "#ff8a3d"}


@pytest.fixture
def ids(api: str) -> Iterator[dict[str, str]]:  # noqa: F811
    """Dois palcos e dois ganchos; o corte usa os primeiros e um trecho foge dos dois padrões."""
    presets = {
        "rosto": ("palco_short", {"arranjo": "cheia", "recortes": _RECORTES, "legenda_y": 60}),
        "dividida": ("palco_short", {"arranjo": "dividida_empilhada", "legenda_cor": "#facc15"}),
        "amarelo": ("gancho_short", {"cor": "#facc15", "realce": "caixa"}),
        "rosa": ("gancho_short", {"cor": "#ff5a72", "realce": "sombra"}),
    }
    criados = {}
    for nome, (tipo, payload) in presets.items():
        corpo = {"nome": nome, "tipo": tipo, "payload": payload}
        criados[nome] = _pedir(f"{api}/presets/layout", "POST", corpo)["id"]
    corte = f"{api}/shorts/corte/{FIRE}"
    _pedir(f"{corte}/palco-padrao", "PUT", {"preset_id": criados["rosto"]})
    _pedir(f"{corte}/gancho-padrao", "PUT", {"preset_id": criados["amarelo"]})
    _pedir(f"{api}/shorts/{_APROVADO}", "PATCH", _PROPRIO)
    yield criados
    _pedir(f"{api}/shorts/{_APROVADO}", "PATCH", {"legenda_y": 0, "gancho_cor": ""})
    _pedir(f"{api}/presets/gancho/padrao-do-canal", "PUT", {"preset_id": ""})
    for preset in criados.values():
        _pedir(f"{api}/presets/layout/{preset}", "DELETE")


@pytest.fixture
def bloco(pagina: Page, ids: dict[str, str]) -> Locator:  # noqa: F811
    pagina.add_init_script(_SERVIDOR_LENTO)
    pagina.on("dialog", lambda dialogo: dialogo.accept())
    _abrir(pagina, TELAS["fire"])
    padroes = pagina.get_by_role("region", name="Padrões do corte")
    expect(_palco(padroes)).to_have_value(ids["rosto"])
    return padroes


def _palco(bloco: Locator) -> Locator:
    return bloco.get_by_label("Palco padrão deste corte")


def _gancho(bloco: Locator) -> Locator:
    return bloco.get_by_label("Gancho padrão deste corte")


def _esperar_salvar(bloco: Locator) -> None:
    selo = bloco.get_by_role("status")
    expect(selo).to_have_text("salvando…")
    expect(selo).to_have_text("salvo")


def _no_banco(api: str, padrao: str) -> dict:  # noqa: F811
    return _pedir(f"{api}/shorts/corte/{FIRE}/{padrao}")


def test_trocar_o_palco_muda_as_linhas_na_hora_e_fica_no_banco(
    pagina: Page,  # noqa: F811
    api: str,  # noqa: F811
    ids: dict[str, str],
    bloco: Locator,
) -> None:
    expect(bloco).to_contain_text("base a 60%")
    expect(bloco).to_contain_text("vem do palco “rosto”")
    _palco(bloco).select_option(ids["dividida"])
    assert _palco(bloco).input_value() == ids["dividida"]
    expect(bloco).to_contain_text("vem do palco “dividida”", timeout=_ATRASO_MS / 2)
    expect(bloco).to_contain_text("amarelo · fonte do canal", timeout=_ATRASO_MS / 2)
    _esperar_salvar(bloco)
    assert _no_banco(api, "palco-padrao")["palco_padrao"] == ids["dividida"]
    assert _palco(bloco).input_value() == ids["dividida"]

    pagina.reload()
    expect(_palco(bloco)).to_have_value(ids["dividida"])


def test_trocar_o_gancho_e_a_estrela_ficam_no_banco(
    api: str,  # noqa: F811
    ids: dict[str, str],
    bloco: Locator,
) -> None:
    _gancho(bloco).select_option(ids["rosa"])
    assert _gancho(bloco).input_value() == ids["rosa"]
    _esperar_salvar(bloco)
    assert _no_banco(api, "gancho-padrao")["gancho_padrao"] == ids["rosa"]
    expect(bloco).to_contain_text("rosa · Sombra · 2,5 s — escolhido neste corte")

    estrela = bloco.get_by_role("button", name="Usar como gancho padrão do canal")
    estrela.click()
    expect(estrela).to_have_attribute("aria-pressed", "true", timeout=_ATRASO_MS / 2)
    _esperar_salvar(bloco)
    assert _pedir(f"{api}/presets/gancho/padrao-do-canal")["preset_id"] == ids["rosa"]

    _gancho(bloco).select_option("")
    _esperar_salvar(bloco)
    assert _no_banco(api, "gancho-padrao")["gancho_padrao"] == ""
    expect(bloco).to_contain_text("rosa · Sombra · 2,5 s — do canal")


def test_fazer_todos_seguirem_devolve_o_trecho_ao_padrao(
    api: str,  # noqa: F811
    bloco: Locator,
) -> None:
    expect(bloco).to_contain_text("lugar da legenda, gancho")
    seguir = bloco.get_by_role("button", name="fazer todos seguirem")
    expect(seguir).to_have_count(2)
    seguir.first.click()
    _esperar_salvar(bloco)
    expect(seguir).to_have_count(1)
    expect(bloco).not_to_contain_text("lugar da legenda")
    seguir.first.click()
    _esperar_salvar(bloco)
    expect(bloco).to_contain_text("Todos os trechos seguem os padrões.")
    trechos = _pedir(f"{api}/shorts/corte/{FIRE}")["shorts"]
    aprovado = next(t for t in trechos if t["id"] == _APROVADO)
    assert (aprovado["legenda_y"], aprovado["gancho_cor"]) == (0, "")


def test_o_lapis_da_legenda_abre_o_palco_e_o_que_se_salva_volta_na_linha(
    pagina: Page,  # noqa: F811
    api: str,  # noqa: F811
    ids: dict[str, str],
    bloco: Locator,
) -> None:
    bloco.get_by_role("button", name="Editar a legenda padrão").click()
    editor = pagina.get_by_role("dialog")
    editor.get_by_label("Cor da legenda: verde do palco").click()
    editor.get_by_role("button", name="Salvar alterações").click()
    expect(editor).to_have_count(0)
    expect(bloco).to_contain_text("verde do palco · fonte do canal · base a 60%")
    expect(bloco.get_by_role("status")).to_have_text("salvo")
    presets = _pedir(f"{api}/presets/layout?tipo=palco_short")
    payload = next(p for p in presets if p["id"] == ids["rosto"])["payload"]
    assert (payload["legenda_cor"], payload["legenda_y"]) == ("#6aaa84", 60)


@pytest.mark.parametrize("nome", ["Criar um palco novo", "Criar um gancho novo"])
def test_criar_um_preset_o_faz_padrao_do_corte(
    pagina: Page,  # noqa: F811
    api: str,  # noqa: F811
    bloco: Locator,
    nome: str,
) -> None:
    bloco.get_by_role("button", name=nome).click()
    editor = pagina.get_by_role("dialog")
    editor.get_by_placeholder("ex.: ").fill("feito agora")
    editor.get_by_role("button", name="Criar preset").click()
    expect(editor).to_have_count(0)
    expect(bloco.get_by_role("status")).to_have_text("salvo")
    linha = _palco(bloco) if "palco" in nome else _gancho(bloco)
    padrao = "palco_padrao" if "palco" in nome else "gancho_padrao"
    no_banco = _no_banco(api, padrao.replace("_", "-"))
    assert no_banco["nome"] == "feito agora"
    assert linha.input_value() == no_banco[padrao]
    _pedir(f"{api}/presets/layout/{no_banco[padrao]}", "DELETE")


def test_a_falha_devolve_o_anterior_e_avisa(
    pagina: Page,  # noqa: F811
    api: str,  # noqa: F811
    ids: dict[str, str],
    bloco: Locator,
) -> None:
    pagina.route(
        "**/palco-padrao",
        lambda r: (
            r.fulfill(status=500, json={"detail": "banco ocupado"})
            if r.request.method == "PUT"
            else r.continue_()
        ),
    )
    _palco(bloco).select_option(ids["dividida"])
    expect(bloco.get_by_role("status")).to_have_text("não salvou")
    expect(bloco).to_contain_text("Não salvou: banco ocupado")
    expect(_palco(bloco)).to_have_value(ids["rosto"])
    assert _no_banco(api, "palco-padrao")["palco_padrao"] == ids["rosto"]


def _falhar(pagina: Page, endereco: str, metodo: str) -> None:  # noqa: F811
    """Só aquele método do endereço passa a falhar; o resto chega ao servidor."""
    pagina.route(
        endereco,
        lambda r: (
            r.fulfill(status=500, json={"detail": "banco ocupado"})
            if r.request.method == metodo
            else r.fallback()
        ),
    )


def test_gravou_mas_nao_releu_a_linha_fica_e_o_selo_nao_diz_salvo(
    pagina: Page,  # noqa: F811
    api: str,  # noqa: F811
    ids: dict[str, str],
    bloco: Locator,
) -> None:
    selo = bloco.get_by_role("status")
    expect(selo).to_have_text("salvo")
    _falhar(pagina, "**/palco-padrao", "GET")
    _palco(bloco).select_option(ids["dividida"])
    expect(selo).to_have_text("não conferido", timeout=20_000)
    expect(_palco(bloco)).to_have_value(ids["dividida"])
    assert _no_banco(api, "palco-padrao")["palco_padrao"] == ids["dividida"]
    pagina.unroute("**/palco-padrao")
    bloco.get_by_role("button", name="tentar de novo").click()
    expect(selo).to_have_text("salvo")


def test_sem_a_lista_de_palcos_a_linha_nao_inventa_o_palco(
    pagina: Page,  # noqa: F811
    bloco: Locator,
) -> None:
    _falhar(pagina, "**/presets/layout?tipo=palco_short", "GET")
    pagina.reload()
    expect(_palco(bloco)).to_be_visible()
    expect(bloco).to_contain_text("carregando…")
    expect(bloco).to_contain_text("não consegui ler", timeout=20_000)
    expect(bloco).not_to_contain_text("o app monta pelo que há no quadro")
    expect(bloco).not_to_contain_text("outro estilo")
    expect(bloco.get_by_role("button", name="Editar a legenda padrão")).to_be_visible()


def test_o_palco_do_preset_que_nao_chega_ao_corte_segue_avisado(
    pagina: Page,  # noqa: F811
    api: str,  # noqa: F811
    ids: dict[str, str],
    bloco: Locator,
) -> None:
    corpo = {
        "nome": "com cabeçalho",
        "tipo": "palco_short",
        "payload": {"arranjo": "cheia", "palco": {"nome": {"visivel": False}}},
    }
    preset = _pedir(f"{api}/presets/layout", "POST", corpo)["id"]
    try:
        pagina.reload()
        _falhar(pagina, "**/palco/do-escopo*", "PUT")
        _palco(bloco).select_option(preset)
        selo, aviso = bloco.get_by_role("status"), bloco.get_by_role("alert")
        expect(aviso).to_contain_text("não chegaram ao corte: banco ocupado")
        _gancho(bloco).select_option(ids["rosa"])
        expect(selo).to_have_text("salvando…")
        expect(selo).to_have_text("não salvou")
        expect(aviso).to_be_visible()
        pagina.unroute("**/palco/do-escopo*")
        bloco.get_by_role("button", name="levar de novo").click()
        expect(selo).to_have_text("salvo")
        expect(aviso).to_have_count(0)
    finally:
        _palco(bloco).select_option(ids["rosto"])
        _esperar_salvar(bloco)
        _pedir(f"{api}/presets/layout/{preset}", "DELETE")


def test_o_clique_no_trecho_que_foge_leva_ate_ele(
    pagina: Page,  # noqa: F811
    bloco: Locator,
) -> None:
    erros = _vigiar(pagina)
    cartao = pagina.locator(f"#trecho-{_APROVADO}")
    bloco.get_by_role("button").filter(has_text="lugar da legenda").click()
    expect(cartao).to_be_in_viewport()
    expect(cartao).to_have_class(re.compile("border-iris"))
    assert erros == []


def test_novo_trecho_e_somar_ficam_fora_do_bloco_e_gravam(
    pagina: Page,  # noqa: F811
    api: str,  # noqa: F811
    bloco: Locator,
) -> None:
    novo = pagina.get_by_role("button", name="Novo trecho em")
    somar = pagina.get_by_label("Somar este instante como segmento")
    expect(bloco.get_by_role("button", name="Novo trecho em")).to_have_count(0)
    expect(bloco.get_by_label("Somar este instante como segmento")).to_have_count(0)

    antes = {t["id"] for t in _pedir(f"{api}/shorts/corte/{FIRE}")["shorts"]}
    with pagina.expect_response(lambda r: r.request.method == "POST"):
        novo.click()
    expect(pagina.locator('[id^="trecho-"]')).to_have_count(len(antes) + 1)
    trechos = _pedir(f"{api}/shorts/corte/{FIRE}")["shorts"]
    criado = next(t["id"] for t in trechos if t["id"] not in antes)
    try:
        with pagina.expect_response(lambda r: r.request.method == "PATCH"):
            somar.select_option(_TRECHO)
        trechos = _pedir(f"{api}/shorts/corte/{FIRE}")["shorts"]
        assert len(next(t for t in trechos if t["id"] == _TRECHO)["segmentos"]) > 1
    finally:
        _pedir(f"{api}/shorts/{_TRECHO}", "PATCH", {"segmentos": []})
        _pedir(f"{api}/shorts/{criado}", "PATCH", {"status": "rejeitado"})


@pytest.mark.parametrize("tema", ["dark", "light", "cinza"])
@pytest.mark.parametrize("janela", [(1280, 720), (1920, 1080)])
def test_nada_vaza_do_bloco_em_nenhum_tema(
    pagina: Page,  # noqa: F811
    bloco: Locator,
    tema: str,
    janela: tuple[int, int],
) -> None:
    pagina.set_viewport_size({"width": janela[0], "height": janela[1]})
    pagina.evaluate("t => { document.documentElement.dataset.theme = t }", tema)
    vazados = bloco.evaluate(
        """raiz => { const r = raiz.getBoundingClientRect();
        return [...raiz.querySelectorAll(':not(option)')].filter(n => {
          const c = n.getBoundingClientRect();
          return c.right > r.right + 1 || c.left < r.left - 1; }).map(n => n.outerHTML.slice(0, 90)) }"""
    )
    assert vazados == []
