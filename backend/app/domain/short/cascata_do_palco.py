"""De quem é o palco que vale para os shorts de um corte (RN-81).

A cascata é a do layout horizontal: o corte vence a live, que vence o canal, e
vazio é "não escolhi", ou seja, herda (RN-10). O que o TRECHO decidiu vem antes de
tudo isto e se resolve campo a campo (`com_palco_do_corte`, RN-11).

Aqui só se escolhe QUAL preset vale. Ele vale inteiro: a legenda e os componentes
(nome, @, cabeçalho) vêm do mesmo preset que o arranjo.
"""

from __future__ import annotations

from collections.abc import Container

ORIGEM_CORTE = "corte"
ORIGEM_LIVE = "live"
ORIGEM_CANAL = "canal"
# Ninguém escolheu: o short cai no automático, como antes de existir cascata.
SEM_ORIGEM = ""


def palco_que_vale(
    do_corte: str, da_live: str, do_canal: str, existentes: Container[str]
) -> tuple[str, str]:
    """(id do preset, de onde ele vem); `("", "")` quando ninguém escolheu.

    O id de um preset que não existe mais é como não ter escolhido: não pode
    barrar o nível de cima.

    >>> palco_que_vale("a", "b", "c", {"a", "b", "c"})
    ('a', 'corte')
    >>> palco_que_vale("", "b", "c", {"a", "b", "c"})
    ('b', 'live')
    >>> palco_que_vale("", "apagado", "c", {"c"})
    ('c', 'canal')
    >>> palco_que_vale("", "", "", {"a"})
    ('', '')
    """
    for preset_id, origem in (
        (do_corte, ORIGEM_CORTE),
        (da_live, ORIGEM_LIVE),
        (do_canal, ORIGEM_CANAL),
    ):
        if preset_id and preset_id in existentes:
            return preset_id, origem
    return "", SEM_ORIGEM
