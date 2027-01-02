"""A transcrição separada onde a fala para: no fim da frase ou no respiro (RN-93).

A linha da legenda quebra por largura de tela, no meio da frase. Quem recorta a live por
ela corta uma palavra da ideia; por isso o resumo só pode começar e acabar nestas bordas.

Puro: sem banco e sem I/O.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.compartilhado.fala_da_live import Fala
from app.domain.projeto.assuntos_da_live import SO_MARCA_DE_SOM
from app.domain.projeto.fala_do_intervalo import palavras_com_tempo
from app.domain.projeto.transcricao_utils import limpar_e_ordenar_transcricao

RESPIRO_SEG = 0.6
# Legenda sem pontuação e sem pausa: acima disto, a fala se divide no maior respiro que tiver.
FALA_LONGA_SEG = 25.0
_PONTA_SEG = 3.0
# Sobra antes e depois da fala, para não comer a primeira sílaba nem a última.
_SOBRA_ANTES_SEG, _SOBRA_DEPOIS_SEG = 0.15, 0.4

_FIM_DE_FRASE = re.compile(r"[.?!…][\"'”’)\]]*$")


@dataclass(frozen=True)
class _Palavra:
    texto: str
    inicio_seg: float
    fim_seg: float


def separar_em_falas(transcricao: list[dict]) -> list[Fala]:
    """As frases da live, em ordem e numeradas do zero; marca de som não é fala."""
    frases: list[list[_Palavra]] = [[]]
    palavras = _palavras(transcricao)
    if not palavras:
        return []
    for atual, proxima in zip(palavras, [*palavras[1:], None], strict=True):
        frases[-1].append(atual)
        if proxima and (_FIM_DE_FRASE.search(atual.texto) or _pausa(atual, proxima) >= RESPIRO_SEG):
            frases.append([])
    curtas = [parte for frase in frases if frase for parte in _dividir_a_longa(frase)]
    fins = [0.0, *(p[-1].fim_seg for p in curtas)]
    inicios = [*(p[0].inicio_seg for p in curtas[1:]), float("inf")]
    return [
        Fala(
            i,
            # 30% e 70% do respiro: duas falas vizinhas nunca disputam o mesmo instante.
            round(p[0].inicio_seg - min(_SOBRA_ANTES_SEG, 0.3 * (p[0].inicio_seg - antes)), 3),
            round(p[-1].fim_seg + min(_SOBRA_DEPOIS_SEG, 0.7 * (depois - p[-1].fim_seg)), 3),
            " ".join(palavra.texto for palavra in p),
        )
        for i, (p, antes, depois) in enumerate(zip(curtas, fins, inicios, strict=False))
    ]


def _palavras(transcricao: list[dict]) -> list[_Palavra]:
    soltas: list[tuple[str, float, float]] = []
    for linha in limpar_e_ordenar_transcricao(transcricao):
        if SO_MARCA_DE_SOM.fullmatch(linha["texto"]):
            continue
        com_tempo = palavras_com_tempo(linha)
        gravadas = linha.get("palavras")
        # Sem o tempo de cada palavra, elas enchem a linha por igual.
        passo = (linha["end"] - linha["start"]) / len(com_tempo)
        for i, (texto, inicio) in enumerate(com_tempo):
            fim = (gravadas[i].get("fim_seg") if gravadas else inicio + passo) or 0
            soltas.append((texto, inicio, fim if fim > inicio else inicio + _dizer(texto)))
    soltas = sorted((p for p in soltas if p[0]), key=lambda p: p[1])
    proximos = [inicio for _, inicio, _ in soltas[1:]] + [float("inf")]
    return [
        _Palavra(texto, inicio, min(fim, proximo))
        for (texto, inicio, fim), proximo in zip(soltas, proximos, strict=False)
    ]


def _dizer(texto: str) -> float:
    """Quanto se leva para dizer a palavra: a legenda do YouTube só diz quando ela começa."""
    return 0.25 + 0.05 * len(texto)


def _pausa(atual: _Palavra, proxima: _Palavra) -> float:
    return proxima.inicio_seg - atual.fim_seg


def _dividir_a_longa(frase: Sequence[_Palavra]) -> list[Sequence[_Palavra]]:
    inicio, fim = frase[0].inicio_seg, frase[-1].fim_seg
    meio = (inicio + fim) / 2
    cortes = [
        (_pausa(a, b), -abs(b.inicio_seg - meio), i)
        for i, (a, b) in enumerate(zip(frase, frase[1:], strict=False), start=1)
        if inicio + _PONTA_SEG <= b.inicio_seg <= fim - _PONTA_SEG
    ]
    if fim - inicio <= FALA_LONGA_SEG or not cortes:
        return [frase]
    *_, onde = max(cortes)
    return [*_dividir_a_longa(frase[:onde]), *_dividir_a_longa(frase[onde:])]
