"""RN-56: o bruto novo já abre a Pós se medindo, e o resultado chega sem nenhum clique.

A resposta é simulada, porque não há vídeo que se meça. Quando se mede, e o que fica gravado,
está em `tests/services/test_medir_todo_bruto_rn56.py`.
"""

# As fixtures da suíte: o parâmetro que pede uma tem o nome dela.
# ruff: noqa: F401, F811

from __future__ import annotations

from playwright.sync_api import Page, expect

from e2e.test_parecer_da_sincronia import (
    _CONTAGEM,
    _LINHA,
    _POUCO_ROSTO,
    _responder_com_o_parecer,
)
from e2e.test_telas import TELAS, _abrir, _vigiar, api, app, navegador, pagina

_MEDINDO = {"situacao": "conferindo", "sobra_ms": 0, "interrompida": False, **_CONTAGEM}


def test_o_resultado_chega_sem_clicar(pagina: Page, api: str) -> None:
    erros = _vigiar(pagina)
    resposta = _responder_com_o_parecer(pagina, api, medicao=_MEDINDO, pode_medir=False)
    _abrir(pagina, TELAS["pos"])
    linha = pagina.locator(_LINHA)
    expect(linha).to_contain_text("Medindo este bruto…")
    resposta["medicao"] = _MEDINDO | {"situacao": "fora", "sobra_ms": 300}
    expect(linha).to_contain_text("parece cerca de 0,3 s depois da voz.", timeout=15_000)
    # Fora do tempo pede decisão: as ações já vêm abertas.
    expect(linha.get_by_role("link", name="Acertar à mão")).to_be_visible()
    assert erros == []
    pagina.unroute_all(behavior="ignoreErrors")


def test_sem_rosto_na_live_nem_no_bruto_o_layout_segue_em_destaque(pagina: Page, api: str) -> None:
    sem_rosto = _MEDINDO | {"situacao": "nao_deu", "janelas_com_rosto": 2}
    _responder_com_o_parecer(
        pagina,
        api,
        base="sem_sinal",
        falta_de_sinal=_POUCO_ROSTO,
        medicao=sem_rosto,
        pode_medir=False,
    )
    _abrir(pagina, TELAS["pos"])
    linha = pagina.locator(_LINHA)
    expect(linha).to_contain_text("só achei rosto no lugar da webcam em 2 de 30 trechos medidos")
    linha.get_by_role("button", name="Conferir o layout").click()
    expect(pagina.get_by_role("tab", name="Layout")).to_have_attribute("aria-selected", "true")
    pagina.unroute_all(behavior="ignoreErrors")
