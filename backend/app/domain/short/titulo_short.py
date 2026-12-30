"""O nome do short, e o que é só etiqueta para achá-lo na lista (RN-91).

O trecho que o operador marca à mão nasce sem título e ganha um rótulo provisório.
Ele serve para a tela; a IA, a capa e a publicação leem o título de verdade. Quem
precisa saber a diferença pergunta aqui, e ninguém compara o texto por conta própria.

O rótulo continua no banco, em vez de uma coluna nova, porque os shorts de antes da
regra só têm ele: reconhecê-lo pelo formato vale para os dois.
"""

from __future__ import annotations

import re

# O corte criado de um trecho removido à mão se chama "[Desvio #4] Trecho manual", e o
# título do corte é o que o short sem nome lê no lugar do dele.
_PROVISORIO = re.compile(r"(?:\[Desvio #\d+\] )?Trecho manual(?: #\d+)?", re.IGNORECASE)
_CITACAO = re.compile(r"\btrecho manual\b", re.IGNORECASE)


def rotulo_de_trecho_manual(numero: int) -> str:
    """O nome de quem nasceu sem título."""
    return f"Trecho manual #{numero}"


def e_provisorio(titulo: str | None) -> bool:
    """Se o nome é só o rótulo. Vazio não é: ali vale o título do corte.

    >>> e_provisorio("Trecho manual #3")
    True
    >>> e_provisorio("O erro dos juros")
    False
    >>> e_provisorio("")
    False
    """
    return bool(_PROVISORIO.fullmatch((titulo or "").strip()))


def titulo_de_verdade(titulo: str | None) -> str:
    """O título, ou vazio quando o que há é o rótulo provisório.

    >>> titulo_de_verdade("Trecho manual #3")
    ''
    """
    return "" if e_provisorio(titulo) else (titulo or "").strip()


def nome_depois_do_post(nome: str, titulo_do_post: str | None) -> str:
    """O nome do short depois de escrito o post: o provisório sai, o digitado fica.

    >>> nome_depois_do_post("Trecho manual #3", "A conta não fecha")
    'A conta não fecha'
    >>> nome_depois_do_post("O erro dos juros", "A conta não fecha")
    'O erro dos juros'
    """
    return (titulo_de_verdade(titulo_do_post) or nome) if e_provisorio(nome) else nome


def cita_o_rotulo(texto: str | None) -> bool:
    """Se um prompt já escrito leva o rótulo dentro: a arte sairia com ele estampado.

    >>> cita_o_rotulo('headline "TRECHO MANUAL #3" in yellow')
    True
    """
    return bool(_CITACAO.search(texto or ""))
