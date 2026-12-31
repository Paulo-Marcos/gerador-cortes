"""RN-80: ouvir o motivo da nota no vídeo da Pós, e daí corrigir ou passar ao próximo.

A nota é simulada: o canal inventado não tem IA. A conta dos tempos está em
`tests/services/test_motivos_no_bruto_rn80.py`.
"""

# As fixtures da suíte: o parâmetro que pede uma tem o nome dela.
# ruff: noqa: F401, F811

from __future__ import annotations

import re

import pytest
from playwright.sync_api import Page, expect

from e2e.dados import CORTE_PRONTO, LIVE
from e2e.test_telas import _abrir, _vigiar, api, app, navegador, pagina

_INICIO = 1200  # onde o CORTE_PRONTO começa na live, em `dados.py`
_FAIXA = '[data-parte="motivo-em-avaliacao"]'
_POS = f"/projetos/{LIVE}/post-production?corte={CORTE_PRONTO}"
_TEMPO_DO_PLAYER = (
    "[...document.querySelectorAll('.num')].map(e => e.textContent).find(t => t.startsWith('t='))"
)


def _motivo(rotulo: str, momento: str, no_bruto: float | None, na_live: float) -> dict:
    return {
        "tipo": "emenda_abrupta",
        "rotulo": rotulo,
        "gravidade": "media",
        "momento": momento,
        "descricao": "A frase começa no meio.",
        "live_seg": na_live - 2,
        "momento_na_live_seg": na_live,
        "momento_no_bruto_seg": no_bruto,
        "sem_momento_no_bruto": None if no_bruto is not None else "removido",
    }


@pytest.fixture
def com_nota(pagina: Page, api: str) -> Page:
    nota = {
        "id": "nota-1",
        "corte_id": CORTE_PRONTO,
        "projeto_id": LIVE,
        "nota": 3,
        "veredito": "aceitavel",
        "parecer": "Quase lá.",
        "apontamentos": [
            _motivo("Emenda abrupta", "00:15", 15, _INICIO + 25),
            _motivo("Já saiu", "00:20", None, _INICIO + 15),
        ],
        "duracao_seg": 40,
        "duracao_hms": "00:00:40",
        "total_emendas": 1,
        "removido_seg": 10,
        "modelo": "sonnet",
        "criado_em": "2026-12-01T15:00:00",
        "do_bruto_atual": True,
        "video_na_pos": "raw",
        "mesmos_trechos": True,
    }
    pagina.route(
        re.compile(f"{re.escape(api)}/avaliacao-bruto/corte/[^/]+$"),
        lambda rota: rota.fulfill(json={"avaliacao": nota}),
    )
    return pagina


def _esperar_o_player_em(pagina: Page, de: float, ate: float) -> None:
    """Dentro da janela e andando: o player foi ao ponto e está tocando."""
    pagina.wait_for_function(
        f"""() => {{
          const t = {_TEMPO_DO_PLAYER};
          const [m, s] = (t ?? 't=99:99').slice(2).split(':').map(Number);
          const seg = m * 60 + s;
          return seg > {de} && seg < {ate};
        }}""",
        timeout=15_000,
    )


def test_na_pos_o_tempo_toca_o_bruto_no_ponto_e_a_faixa_nao_cobre_o_video(com_nota: Page) -> None:
    erros = _vigiar(com_nota)
    _abrir(com_nota, _POS)
    # O corte já tem render: sem escolher, a Pós mostra o vídeo final, que é outro arquivo.
    com_nota.get_by_title("Ver os motivos da nota do bruto").click()
    com_nota.get_by_role("link", name="Emenda abrupta: Na Pós 00:15").click()

    expect(com_nota.get_by_role("dialog")).to_have_count(0)
    faixa = com_nota.locator(_FAIXA)
    expect(faixa).to_contain_text("Motivo 1 de 2 · Emenda abrupta 00:15")
    _esperar_o_player_em(com_nota, 11, 25)
    fontes = com_nota.locator('[data-testid="caixa-da-previa"] video').evaluate_all(
        "videos => videos.map(v => v.currentSrc || v.src)"
    )
    assert fontes and not any("upload_ready" in f for f in fontes), fontes
    da_faixa = faixa.bounding_box()
    do_video = com_nota.get_by_test_id("caixa-da-previa").bounding_box()
    assert da_faixa and do_video and da_faixa["y"] + da_faixa["height"] <= do_video["y"]
    com_nota.unroute_all(behavior="ignoreErrors")
    assert erros == []


def test_do_motivo_ao_proximo_e_a_tela_de_corte_e_de_volta(com_nota: Page) -> None:
    _abrir(com_nota, f"{_POS}&nota=nota-1&motivo=0")
    faixa = com_nota.locator(_FAIXA)
    faixa.get_by_role("button", name="Próximo motivo").click()
    expect(faixa).to_contain_text("o trecho foi removido dele")
    faixa.get_by_role("link", name="Corrigir na tela de corte").click()
    expect(com_nota).to_have_url(re.compile(rf"fase=1&ponto={_INICIO + 13}$"))
    com_nota.go_back()
    expect(faixa).to_contain_text("Motivo 2 de 2")
    com_nota.unroute_all(behavior="ignoreErrors")


def test_da_tela_de_corte_o_tempo_da_pos_abre_a_pos_tocando(com_nota: Page) -> None:
    _abrir(com_nota, f"/projetos/{LIVE}/cortes/{CORTE_PRONTO}?fase=1")
    com_nota.get_by_title("Ver os motivos da nota do bruto").click()
    expect(com_nota.get_by_role("button", name="Emenda abrupta: No corte 00:25")).to_be_visible()
    com_nota.get_by_role("link", name="Emenda abrupta: Na Pós 00:15").click()
    expect(com_nota.locator(_FAIXA)).to_contain_text("Motivo 1 de 2")
    _esperar_o_player_em(com_nota, 11, 25)
    com_nota.unroute_all(behavior="ignoreErrors")
