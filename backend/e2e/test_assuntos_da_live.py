"""O mapa de assuntos no editor (RN-75), com a resposta da rota simulada: a suíte não tem IA."""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, Route, expect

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

# O vídeo da suíte tem 40 s: com assuntos de 2 s, o player alcança todos.
_DURACAO = 2
_ASSUNTOS = [
    {
        "id": f"assunto-{n}",
        "inicio_seg": n * _DURACAO,
        "fim_seg": (n + 1) * _DURACAO,
        "titulo": f"Assunto inventado {n}",
        "resumo": "Um resumo inventado, de uma frase.",
        "tema_sugerido": "",
        "sem_fala": False,
    }
    for n in range(18)
]


def _responder(pagina: Page, situacao: str, assuntos: list[dict]) -> None:  # noqa: F811
    def rota(r: Route) -> None:
        r.fulfill(json={"situacao": situacao, "motivo": "", "assuntos": assuntos})

    pagina.route("**/api/projetos/*/assuntos", rota)


def test_a_lista_abre_no_assunto_do_momento_e_o_clique_leva_o_player(
    pagina: Page,  # noqa: F811
) -> None:
    erros = _vigiar(pagina)
    _responder(pagina, "pronto", _ASSUNTOS)
    _abrir(pagina, TELAS["editor"])
    do_momento = pagina.locator("[data-parte=assunto-do-momento]")
    # O corte começa depois do fim do vídeo da suíte, e o player para no último.
    expect(do_momento).to_have_text("Assunto inventado 17")

    abrir = pagina.get_by_role("button", name="Assuntos · 18")
    abrir.click()
    lista = pagina.get_by_role("dialog", name="Assuntos da live")
    expect(lista.locator("[aria-current=true]")).to_be_in_viewport(ratio=1)
    expect(lista.get_by_role("button", name="Fechar")).to_be_in_viewport(ratio=1)
    assert rolagem_indevida(pagina) == []

    lista.get_by_role("button", name="Assunto inventado 9").click()
    expect(do_momento).to_have_text("Assunto inventado 9")
    expect(lista).to_be_visible()

    pagina.keyboard.press("Escape")
    expect(lista).to_have_count(0)
    expect(abrir).to_be_focused()
    assert erros == []


@pytest.mark.parametrize(
    ("situacao", "texto"),
    [
        ("na_fila", "Os assuntos da live saem no fim da análise."),
        ("gerando", "Separando os assuntos da live…"),
        ("sem_mapa", "Gerar assuntos"),
    ],
)
def test_sem_o_mapa_a_linha_diz_em_que_pe_esta(
    pagina: Page,  # noqa: F811
    situacao: str,
    texto: str,
) -> None:
    _responder(pagina, situacao, [])
    _abrir(pagina, TELAS["editor"])
    expect(pagina.get_by_text(texto)).to_be_visible()
    assert rolagem_indevida(pagina) == []
