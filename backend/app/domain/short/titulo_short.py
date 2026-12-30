"""O nome do short, e o que é só etiqueta para achá-lo na lista (RN-91).

O reconhecimento do rótulo é o mesmo do corte e mora em `compartilhado/titulo_provisorio`.
"""

from __future__ import annotations

from app.domain.compartilhado.titulo_provisorio import (
    cita_o_rotulo,
    e_provisorio,
    titulo_de_verdade,
)

__all__ = [
    "cita_o_rotulo",
    "e_provisorio",
    "nome_depois_do_post",
    "rotulo_de_trecho_manual",
    "titulo_de_verdade",
]


def rotulo_de_trecho_manual(numero: int) -> str:
    """O nome de quem nasceu sem título."""
    return f"Trecho manual #{numero}"


def nome_depois_do_post(nome: str, titulo_do_post: str | None) -> str:
    """O nome do short depois de escrito o post: o provisório sai, o digitado fica.

    >>> nome_depois_do_post("Trecho manual #3", "A conta não fecha")
    'A conta não fecha'
    >>> nome_depois_do_post("O erro dos juros", "A conta não fecha")
    'O erro dos juros'
    """
    return (titulo_de_verdade(titulo_do_post) or nome) if e_provisorio(nome) else nome
