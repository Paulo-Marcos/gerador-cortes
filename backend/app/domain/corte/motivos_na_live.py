"""RN-80 (D-1344): os motivos da nota do bruto, levados ao ponto da live.

O avaliador lê o bruto e diz o tempo dele ("10:54"); a tela de corte trabalha no tempo da
live. Aqui o motivo ganha o `live_seg`, onde o player chega para ouvi-lo. A conta usa os
trechos guardados com a própria nota: sem eles o motivo fica sem ponto, porque é melhor não
levar do que levar ao lugar errado.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from app.domain.compartilhado.tempo_da_live import Trecho, instante_na_live

# "+00:05" é a fala que vem depois do fim do corte: não toca no bruto, e não tem ponto nele.
_TEMPO = re.compile(r"(?<![+\d:])\d+(?::\d{2}){1,2}")
# O defeito se ouve na passagem. O recuo é no bruto: na live, cairia no pedaço que saiu.
_ANTECEDENCIA_SEG = 2


def ligar_a_live(apontamentos: list[dict], trechos: Sequence[Trecho]) -> list[dict]:
    """Os apontamentos com `live_seg`; `None` no que não tem tempo legível ou sem `trechos`.

    Exemplo:
        >>> ligar_a_live([{"momento": "00:15"}], [(100.0, 110.0), (120.0, 140.0)])
        [{'momento': '00:15', 'live_seg': 123.0}]
    """
    return [{**a, "live_seg": _chegada(a.get("momento"), trechos)} for a in apontamentos]


def segundos_do_momento(momento: object) -> int | None:
    """O tempo que o avaliador escreveu, em segundos; `None` sem tempo do bruto legível."""
    achado = _TEMPO.search(str(momento or ""))
    if not achado:
        return None
    segundos = 0
    for parte in achado.group().split(":"):
        segundos = segundos * 60 + int(parte)
    return segundos


def _chegada(momento: object, trechos: Sequence[Trecho]) -> float | None:
    segundos = segundos_do_momento(momento)
    if segundos is None:
        return None
    return instante_na_live(max(segundos - _ANTECEDENCIA_SEG, 0), trechos)
