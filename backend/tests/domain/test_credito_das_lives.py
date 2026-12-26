"""RN-71: o crédito das lives de um vídeo montado."""

from __future__ import annotations

import re

import pytest
from app.domain.passagem.credito_das_lives import creditar, lives_de_origem, sem_credito
from app.domain.passagem.montagem import ItemDaMontagem
from app.domain.passagem.video_montado import VideoMontado

_A, _B = "aaaaaaaaaaa", "bbbbbbbbbbb"
_FOLGA = 5000


def _item(video: str, inicio: float, titulo: str = "Live", **campos) -> ItemDaMontagem:
    return ItemDaMontagem(
        passagem_id=f"{video}{inicio}",
        video_id=video,
        titulo_da_live=titulo,
        inicio_seg=inicio,
        fim_seg=inicio + 10,
        fala="",
        url_da_live="",
        **{"data_da_live": "20261128", **campos},
    )


def _credito(*itens: ItemDaMontagem, modelo: str = "{link_live}", cabe: int = _FOLGA) -> str:
    return creditar(modelo, lives_de_origem(itens), cabe)


def _url(video: str, inicio: int) -> str:
    return f"https://www.youtube.com/watch?v={video}&t={inicio}s"


def test_cada_live_uma_vez_na_ordem_do_video_com_o_link_de_cada_passagem():
    texto = _credito(_item(_B, 300.9, "Ética"), _item(_A, 5, "Platão"), _item(_B, 60, "Ética"))
    assert texto.splitlines() == [
        f"Ética (28/11/2026): {_url(_B, 300)}",
        _url(_B, 60),
        f"Platão (28/11/2026): {_url(_A, 5)}",
    ]


@pytest.mark.parametrize(
    ("modelo", "esperado"),
    [
        ("Apoie: {link_live}\nInscreva-se", "Apoie:\nLISTA\nInscreva-se"),
        ("Apoie\n{link_live}", "Apoie\nLISTA"),
        ("Veja {link_live}.", "Veja\nLISTA\n."),
        ("Apoie o criador.\n", "Apoie o criador.\nLISTA"),
        ("", "LISTA"),
    ],
)
def test_a_lista_entra_em_linhas_so_dela_no_texto_do_canal(modelo, esperado):
    lista = f"Live (28/11/2026): {_url(_A, 0)}"
    assert _credito(_item(_A, 0), modelo=modelo) == esperado.replace("LISTA", lista)


def test_o_titulo_nao_leva_o_que_o_youtube_recusa_nem_marca_de_tempo():
    texto = _credito(_item(_A, 0, "00:00 <Platão>\nao vivo às 20:30"))
    assert texto.startswith("00h00 Platão ao vivo às 20h30 (28/11/2026): https://")
    assert not re.search(r"\d:\d\d|[<>]", texto)


def test_sem_titulo_ou_sem_data_ainda_tem_nome():
    assert _credito(_item(_A, 0, "")).startswith("Live de 28/11/2026: ")
    assert _credito(_item(_A, 0, "Platão", data_da_live="")).startswith("Platão: ")
    assert _credito(_item(_A, 0, "", data_da_live="")).startswith("Live sem título: ")


def test_o_que_nao_cabe_sai_do_menos_para_o_mais_importante():
    itens = [_item(_A, 5, "Açaí"), _item(_A, 60, "Açaí"), _item(_B, 7, "Ética")]
    inteiro = _credito(*itens)
    # Conta em bytes: as letras acentuadas valem dois.
    assert len(inteiro.encode()) > len(inteiro)
    assert _credito(*itens, cabe=len(inteiro.encode())) == inteiro

    sem_extras = _credito(*itens, cabe=len(inteiro.encode()) - 1)
    assert _url(_A, 60) not in sem_extras and "Açaí" in sem_extras and "Ética" in sem_extras
    so_links = _credito(*itens, cabe=len(sem_extras.encode()) - 1)
    assert so_links.splitlines() == [_url(_A, 5), _url(_B, 7)]
    uma = _credito(*itens, cabe=len(so_links) - 1)
    assert uma == _url(_A, 5)
    assert sem_credito(lives_de_origem(itens), uma) == ["Ética (28/11/2026)"]
    assert _credito(*itens, cabe=10) == ""


def test_a_live_sem_link_possivel_entra_pelo_titulo_e_fica_na_lista_do_que_falta():
    itens = [_item(_A, 5, "Platão"), _item("arquivo", 0, "Fita antiga")]
    texto = _credito(*itens)
    assert texto.splitlines()[1] == "Fita antiga (28/11/2026)"
    assert sem_credito(lives_de_origem(itens), texto) == ["Fita antiga (28/11/2026)"]


@pytest.mark.parametrize(
    "link",
    [f"https://youtu.be/{_A}?t=5.", f"(https://www.youtube.com/live/{_A})", f"youtu.be/{_A}"],
)
def test_o_link_escrito_a_mao_em_qualquer_forma_credita(link):
    assert sem_credito(lives_de_origem([_item(_A, 5)]), f"Veja {link}") == []
    # Colado na pontuação da frase, continua valendo.
    assert sem_credito(lives_de_origem([_item(_A, 5)]), f"(Veja {link}!)") == []


def test_descricao_vazia_ainda_nao_deve_nada_e_a_escrita_sem_link_deve():
    lives = lives_de_origem([_item(_A, 5, "Platão")])
    assert sem_credito(lives, "  ") == []
    assert sem_credito(lives, "Só o meu texto. https://youtu.be/ccccccccccc") == [
        "Platão (28/11/2026)"
    ]


def test_o_corte_so_credita_as_passagens_que_estao_nele():
    video = VideoMontado("t", "Tema", [_item(_A, 0), _item(_B, 0)])
    assert [i.video_id for i in video.itens_no_trecho(0, 10)] == [_A]
    assert [i.video_id for i in video.itens_no_trecho(10, 20)] == [_B]
    assert [i.video_id for i in video.itens_no_trecho(9.9, 10.1)] == [_A, _B]
