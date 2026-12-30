"""O rótulo de quem nasceu sem título, do corte e do short (RN-33 e RN-91).

Ele serve para achar o item na lista. A IA, a capa e a publicação leem o título de
verdade, e quem precisa saber a diferença pergunta aqui. O rótulo continua no banco, em
vez de uma coluna nova, porque os itens de antes da regra só têm ele: reconhecê-lo pelo
formato vale para todos.
"""

from __future__ import annotations

import re

# O trecho removido que vira corte é "[Desvio #4] <motivo>". Com o motivo que o editor põe
# sozinho ("Trecho manual"), ou sem nenhum, é rótulo; com motivo escrito, é título.
_DESVIO = r"\[Desvio #\d+\]"
_MANUAL = r"(?:Trecho manual(?: #\d+)?|Corte manual #\d+)"
# Dividir um corte soma " (2)" ao nome: "Corte manual #2 (2) (2)" existe na PROD.
_PROVISORIO = re.compile(rf"(?:{_DESVIO}|(?:{_DESVIO} )?{_MANUAL})(?: \(\d+\))*", re.IGNORECASE)
# "Corte manual" sem número é português comum, e pode ser o assunto do prompt.
_CITACAO = re.compile(r"\b(?:trecho manual\b|corte manual #\d)", re.IGNORECASE)


def e_provisorio(titulo: str | None) -> bool:
    """Se o nome é só o rótulo. Vazio não é.

    >>> e_provisorio("Trecho manual #3"), e_provisorio("Corte manual #2 (2)")
    (True, True)
    >>> e_provisorio("[Desvio #4] A tangente sobre juros"), e_provisorio("")
    (False, False)
    """
    return bool(_PROVISORIO.fullmatch((titulo or "").strip()))


def titulo_de_verdade(titulo: str | None) -> str:
    """O título, ou vazio quando o que há é o rótulo provisório.

    >>> titulo_de_verdade("Trecho manual #3")
    ''
    """
    return "" if e_provisorio(titulo) else (titulo or "").strip()


def cita_o_rotulo(texto: str | None) -> bool:
    """Se um prompt já escrito leva o rótulo dentro: a arte sairia com ele estampado.

    >>> cita_o_rotulo('headline "TRECHO MANUAL #3" in yellow')
    True
    """
    return bool(_CITACAO.search(texto or ""))
