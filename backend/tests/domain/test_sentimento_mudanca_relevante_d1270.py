"""RN-45: a nota de sentimento só se refaz com mudança relevante de engajamento (D-1270)."""

import pytest
from app.domain.live_candidata.ranking_lives import mudou_de_forma_relevante


@pytest.mark.parametrize(
    ("antes", "agora", "mudou"),
    [
        (100, 119, False),
        (100, 120, True),
        (100, 81, False),
        (100, 80, True),  # likes também caem
        (15, 18, True),  # 20% exatos, sem erro de ponto flutuante
        (0, 0, False),
        (0, 1, True),
        (None, 10, True),  # sem a marca da avaliação não há com o que comparar
    ],
)
def test_vinte_por_cento_ou_mais_e_mudanca_relevante(antes, agora, mudou):
    assert mudou_de_forma_relevante(antes, agora) is mudou
