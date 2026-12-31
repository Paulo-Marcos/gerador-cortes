"""As bordas dos trechos do bruto em quadros inteiros da live (RN-81).

O corte de um trecho fecha a imagem no quadro seguinte, e a voz para no instante pedido. Com
a borda no meio de um quadro, cada emenda soma até um quadro ao arquivo, e a conta dos
trechos não sabe disso: em 60 emendas a 30 fps, cena e legenda entravam 0,9 s antes da fala.
Com a borda num quadro de verdade, a conta e o arquivo são o mesmo número.

Módulo puro. Trecho é `(início, fim)` na live, na ordem em que toca no bruto.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from itertools import product

from app.domain.compartilhado.tempo_da_live import Trecho

# Fora daqui o ffmpeg não usa a taxa que o arquivo declara, ou um quadro dura mais que o
# menor trecho (0,1 s).
_TAXA_MINIMA, _TAXA_MAXIMA = 10, 210
# Com a média longe da taxa declarada, o ffmpeg pode escolher outra taxa para a saída.
_DIFERENCA_DA_MEDIA = 0.1
# O quadro que começa exatamente no fim do corte às vezes entrava, por arredondamento.
_FOLGA_NO_FIM_SEG = 0.001


@dataclass(frozen=True)
class GradeDeQuadros:
    """Onde caem os quadros da live: o quadro `n` começa em `fase_seg + n / taxa`."""

    taxa: Fraction
    # A imagem pode começar depois da voz (no MKV do ffmpeg, 21 ms).
    fase_seg: float = 0.0
    duracao_seg: float | None = None

    def instante(self, quadro: int) -> float:
        # Para baixo: um milissegundo depois do começo do quadro, e ele ficaria de fora.
        return max(0, math.floor((self.fase_seg + quadro / self.taxa) * 1000 + 1e-6)) / 1000

    def posicao(self, segundo: float) -> float:
        """O segundo da live em quadros, com a fração."""
        return round((segundo - self.fase_seg) * float(self.taxa), 4)


def tem_quadro_previsivel(taxa: Fraction, media: Fraction) -> bool:
    """Dá para saber em que taxa o corte sai? Falso = live de taxa muito variável.

    Exemplo:
        >>> tem_quadro_previsivel(Fraction(30), Fraction(2960, 100))
        True
        >>> tem_quadro_previsivel(Fraction(60), Fraction(33))
        False
    """
    return (
        _TAXA_MINIMA <= taxa <= _TAXA_MAXIMA and abs(1 - float(media / taxa)) <= _DIFERENCA_DA_MEDIA
    )


def ajustar_aos_quadros(trechos: Sequence[Trecho], grade: GradeDeQuadros) -> list[Trecho]:
    """Os trechos com cada borda no quadro de baixo ou no de cima.

    Dos dois, fica o que deixa a soma a no máximo meio quadro da soma pedida: arredondar cada
    borda sozinha acumularia, e a fala no tempo do corte (que sai da edição) se afastaria do
    vídeo. As bordas guardam a ordem que têm na live, então nenhum quadro se repete nem se
    inverte, e duas bordas iguais continuam iguais.

    Exemplo:
        >>> ajustar_aos_quadros([(1.01, 2.02), (3.0, 4.0)], GradeDeQuadros(Fraction(10)))
        [(1.0, 2.0), (3.0, 4.0)]
    """
    quadros: dict[float, int] = {}
    pedido = saida = 0.0
    ajustados: list[Trecho] = []
    for comeca, acaba in trechos:
        de, ate = grade.posicao(comeca), grade.posicao(acaba)
        pedido += ate - de
        pares = [
            (i, f)
            for i, f in product(
                _candidatos(comeca, quadros, grade), _candidatos(acaba, quadros, grade)
            )
            if f > i
        ]
        if not pares:
            # Menor que um quadro: some se for arredondado.
            ajustados.append((comeca, acaba))
            saida += ate - de
            continue
        faltava = pedido - saida
        inicio, fim = min(
            pares,
            key=lambda par: (
                max(0.0, round(abs(par[1] - par[0] - faltava) - 0.5, 3)),
                abs(par[0] - de) + abs(par[1] - ate),
            ),
        )
        quadros[comeca], quadros[acaba] = inicio, fim
        saida += fim - inicio
        ajustados.append((grade.instante(inicio), grade.instante(fim)))
    return ajustados


def pedir_sem_o_quadro_seguinte(trechos: Sequence[Trecho]) -> list[Trecho]:
    """Os trechos como o ffmpeg os recebe: o fim 1 ms antes, sem mudar a conta de quadros."""
    return [(comeca, round(acaba - _FOLGA_NO_FIM_SEG, 3)) for comeca, acaba in trechos]


def _candidatos(borda: float, quadros: dict[float, int], grade: GradeDeQuadros) -> list[int]:
    """O quadro de baixo e o de cima, sem passar por cima das bordas vizinhas já postas."""
    if borda in quadros:
        return [quadros[borda]]
    exata = grade.posicao(borda)
    opcoes = {math.floor(exata), math.ceil(exata)}
    if grade.duracao_seg is not None:
        # Depois do último quadro inteiro da live não há imagem para pedir.
        ultimo = math.floor(grade.posicao(grade.duracao_seg))
        opcoes = {min(q, ultimo) for q in opcoes}
    minimo = max((q for b, q in quadros.items() if b < borda), default=0)
    maximo = min((q for b, q in quadros.items() if b > borda), default=max(opcoes))
    return [q for q in sorted(opcoes) if minimo <= q <= maximo]
