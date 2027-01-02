"""O que pode virar passagem guardada para um tema, e quando dois temas são o mesmo (RN-60).

A passagem é um intervalo CONTÍNUO da live, no tempo da live. O corte inteiro é o que
vai do início ao fim dele: os desvios e a ordem dos blocos são decisões daquele vídeo e
não entram, senão o início, o fim e a fala deixariam de descrever o mesmo pedaço.
"""

from __future__ import annotations

import math
import unicodedata
from dataclasses import dataclass

from app.domain.compartilhado.erros import PedidoInvalido
from app.domain.compartilhado.time_convert import seg_to_hms_short

TAMANHO_DO_NOME_DO_TEMA = 80

# `duracao_segundos` da live é um inteiro truncado: o último instante passa um pouco dele.
_FOLGA_DO_FIM_DA_LIVE_SEG = 1.0


@dataclass(frozen=True)
class Intervalo:
    """Um pedaço da live, em segundos da live."""

    inicio_seg: float
    fim_seg: float

    def cruza(self, outro: Intervalo) -> bool:
        """Se os dois têm algum instante em comum; encostar na borda não conta."""
        return self.inicio_seg < outro.fim_seg and outro.inicio_seg < self.fim_seg


def intervalo_da_passagem(
    inicio_seg: float, fim_seg: float, *, corte: Intervalo | None, duracao_da_live_seg: float
) -> Intervalo:
    """O intervalo a guardar, no milissegundo, ou `PedidoInvalido` com o que corrigir.

    O milissegundo é a precisão da tela: é ele que faz o mesmo intervalo marcado duas
    vezes ser reconhecido como o mesmo. Duração 0 é live de duração desconhecida.
    `corte` nulo é a passagem que não sai de um corte, a do resumo da live (RN-93).
    """
    if not (math.isfinite(inicio_seg) and math.isfinite(fim_seg)) or inicio_seg < 0:
        raise PedidoInvalido("O início e o fim precisam ser tempos da live.")
    intervalo = Intervalo(round(inicio_seg, 3), round(fim_seg, 3))
    if intervalo.fim_seg <= intervalo.inicio_seg:
        raise PedidoInvalido("O fim precisa vir depois do início.")
    if 0 < duracao_da_live_seg < intervalo.fim_seg - _FOLGA_DO_FIM_DA_LIVE_SEG:
        raise PedidoInvalido(
            f"O fim passa do fim da live, que tem {seg_to_hms_short(duracao_da_live_seg)}."
        )
    if corte and not intervalo.cruza(corte):
        # Fora do corte, a passagem não apareceria na lista dele nem teria como ser desfeita.
        raise PedidoInvalido("O intervalo precisa passar por este corte.")
    return intervalo


def nome_do_tema(texto: str) -> str:
    """O nome como o operador o escreveu, sem espaço sobrando, ou `PedidoInvalido`."""
    nome = " ".join(texto.split())
    if not chave_do_tema(nome):
        raise PedidoInvalido("Dê um nome ao tema.")
    if len(nome) > TAMANHO_DO_NOME_DO_TEMA:
        raise PedidoInvalido(f"O nome do tema tem no máximo {TAMANHO_DO_NOME_DO_TEMA} caracteres.")
    return nome


def chave_do_tema(nome: str) -> str:
    """O que faz dois nomes serem o mesmo tema: caixa, acento e espaço não contam.

    Exemplo:
        >>> chave_do_tema("  Política   Internacional ")
        'politica internacional'
    """
    sem_acento = "".join(
        letra for letra in unicodedata.normalize("NFD", nome) if not unicodedata.combining(letra)
    )
    return " ".join(sem_acento.casefold().split())
