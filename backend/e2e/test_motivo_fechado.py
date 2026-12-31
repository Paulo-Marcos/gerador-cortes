"""RN-80: fechada a faixa do motivo, a Pós volta ao vídeo que mostraria sem ele."""

# As fixtures da suíte: o parâmetro que pede uma tem o nome dela.
# ruff: noqa: F401, F811

from __future__ import annotations

from playwright.sync_api import Page

from e2e.test_motivo_na_pos import _FAIXA, _POS, com_nota
from e2e.test_telas import _abrir, api, app, navegador, pagina


def _esperar_o_final(pagina: Page, *, no_ar: bool) -> None:
    """O corte já tem render: o vídeo da Pós sem o motivo é o `upload_ready`."""
    pagina.wait_for_function(
        """(noAr) => {
          const videos = [...document.querySelectorAll('[data-testid="caixa-da-previa"] video')];
          const fontes = videos.map(v => v.currentSrc || v.src).filter(Boolean);
          return fontes.length > 0 && fontes.every(f => f.includes('upload_ready') === noAr);
        }""",
        arg=no_ar,
        timeout=15_000,
    )


def test_fechar_a_faixa_devolve_o_video_final(com_nota: Page) -> None:
    _abrir(com_nota, _POS)
    _esperar_o_final(com_nota, no_ar=True)
    com_nota.get_by_title("Ver os motivos da nota do bruto").click()
    com_nota.get_by_role("link", name="Emenda abrupta: Na Pós 00:15").click()
    _esperar_o_final(com_nota, no_ar=False)
    com_nota.locator(_FAIXA).get_by_role("button", name="Fechar o motivo").click()
    _esperar_o_final(com_nota, no_ar=True)
    com_nota.unroute_all(behavior="ignoreErrors")
