"""D-1351: um ícone qualquer terminado em "post" não pode esconder o "Postar" da barra."""

from app.services.instagram_reels import SELETORES

from tests.services.test_instagram_alvo_de_criar_d1351 import _item, aba  # noqa: F401


def test_outro_icone_terminado_em_post_nao_desliga_o_postar_da_barra(aba):  # noqa: F811
    aba.set_content(_item("Save post") + _item("Postar"))

    alvo = aba.locator(SELETORES["botao_criar"]).first

    assert alvo.count() == 1
    assert alvo.locator("svg").get_attribute("aria-label") == "Postar"
