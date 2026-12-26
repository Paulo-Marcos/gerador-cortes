"""Onde cada pergunta do roteiro cai no vídeo montado (RN-77)."""

import pytest
from app.domain.passagem.montagem import ItemDaMontagem
from app.domain.passagem.video_montado import VideoMontado


def montado(*passagens: tuple[str, float]) -> VideoMontado:
    itens = [
        ItemDaMontagem(f"p{n}", "v", "", "", "", 500.0, 500.0 + dura, "", pergunta)
        for n, (pergunta, dura) in enumerate(passagens)
    ]
    return VideoMontado("t1", "Tema", itens)


@pytest.mark.parametrize(
    ("passagens", "esperado"),
    [
        ([("A?", 20), ("B?", 30.05)], [("A?", 0, 20), ("B?", 20, 50.1)]),
        ([("A?", 20), ("", 10), ("B?", 30)], [("A?", 0, 30), ("B?", 30, 60)]),
        ([("", 5), ("A?", 20), ("B?", 30), ("", 5)], [("A?", 0, 25), ("B?", 25, 60)]),
        ([("", 20), ("", 30)], []),
    ],
    ids=["uma por passagem", "sem pergunta no meio", "nas pontas", "nenhuma"],
)
def test_cada_pergunta_vai_ate_a_proxima(passagens, esperado):
    assert montado(*passagens).perguntas == esperado
