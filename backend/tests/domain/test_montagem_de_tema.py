"""RN-66: o roteiro do vídeo é a lista das passagens, com a pergunta e o papel de cada uma."""

from __future__ import annotations

import pytest
from app.domain.compartilhado.erros import PedidoInvalido
from app.domain.passagem.montagem import (
    TAMANHO_DA_PERGUNTA,
    Escolha,
    ItemDaMontagem,
    PapelDaPassagem,
    itens_do_json,
    itens_para_json,
    montar_itens,
)


def _copia(id_: str, inicio: float = 0.0) -> ItemDaMontagem:
    return ItemDaMontagem(id_, "abcdefghijk", "u", "Live", "20261020", inicio, inicio + 5, "fala")


COPIAS = {"a": _copia("a"), "b": _copia("b", 10), "a-de-novo": _copia("a-de-novo")}


def test_a_ordem_e_a_das_escolhas_e_a_pergunta_anda_com_a_passagem():
    itens = montar_itens(
        [Escolha("b", "  O que é \n a caverna? ", PapelDaPassagem.ABERTURA), Escolha("a")], COPIAS
    )
    assert [(i.passagem_id, i.pergunta, i.papel) for i in itens] == [
        ("b", "O que é a caverna?", "abertura"),
        ("a", "", None),
    ]
    assert itens[0].fala == "fala"


@pytest.mark.parametrize(
    ("ids", "motivo"),
    [
        (["a", "sumiu"], "já não está guardada"),
        (["a", "a"], "duas vezes"),
        # Tirada do tema e guardada de novo: o id é outro, o pedaço da live é o mesmo.
        (["a", "a-de-novo"], "duas vezes"),
    ],
)
def test_recusa_passagem_que_nao_existe_ou_se_repete(ids, motivo):
    with pytest.raises(PedidoInvalido, match=motivo):
        montar_itens([Escolha(i) for i in ids], COPIAS)


def test_a_pergunta_tem_limite():
    assert montar_itens([Escolha("a", "x" * TAMANHO_DA_PERGUNTA)], COPIAS)
    with pytest.raises(PedidoInvalido, match="300"):
        montar_itens([Escolha("a", "x" * (TAMANHO_DA_PERGUNTA + 1))], COPIAS)


def test_o_que_se_grava_volta_igual():
    itens = montar_itens(
        [Escolha("a", "Por quê?", PapelDaPassagem.CONCLUSAO), Escolha("b")], COPIAS
    )
    assert itens_do_json(itens_para_json(itens)) == itens
    assert isinstance(itens_do_json(itens_para_json(itens))[0].papel, PapelDaPassagem)
