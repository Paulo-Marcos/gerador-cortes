"""RN-80: o ponto do motivo nos dois lugares em que o operador o confere.

Ele ouve o motivo no vídeo que a Pós toca, já sem os trechos removidos, e corrige na tela de
corte, no tempo da live. O avaliador escreveu o tempo do bruto que leu, e o da Pós pode ser
outro: a conta vai do bruto da nota para a live, e da live para o vídeo de agora. Sem certeza
de onde o ponto está, o motivo fica sem o tempo e diz por quê.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from app.domain.compartilhado.tempo_da_live import Trecho, instante_na_live, instante_no_bruto
from app.domain.corte.motivos_na_live import segundos_do_momento

MotivoSemTempo = Literal["sem_tempo", "nota_antiga", "video_desconhecido", "removido"]

# O tempo vem em segundos inteiros: a fala do último segundo pode passar do fim por isto.
_ARREDONDAMENTO_SEG = 1.0


def ligar_ao_bruto(
    apontamentos: list[dict], da_nota: Sequence[Trecho], do_video: Sequence[Trecho] | None
) -> list[dict]:
    """Os apontamentos com o ponto na live e no vídeo da Pós, ou o porquê de não ter o segundo.

    `da_nota` são os trechos avaliados; `do_video`, os do vídeo que a Pós toca (`None` = não
    se sabe). `live_seg` é onde o player chega; `momento_na_live_seg`, o ponto em si.

    Exemplo:
        >>> ligar_ao_bruto([{"momento": "00:15"}], [(100.0, 110.0), (120.0, 140.0)], [(120.0, 140.0)])
        [{'momento': '00:15', 'momento_na_live_seg': 125.0, 'momento_no_bruto_seg': 5.0, 'sem_momento_no_bruto': None}]
    """
    return [{**a, **_dois_tempos(a.get("momento"), da_nota, do_video)} for a in apontamentos]


def _dois_tempos(
    momento: object, da_nota: Sequence[Trecho], do_video: Sequence[Trecho] | None
) -> dict:
    segundos = segundos_do_momento(momento)
    if segundos is None:
        return _sem("sem_tempo")
    if not da_nota:
        return _sem("nota_antiga")
    na_live = instante_na_live(segundos, da_nota)
    if na_live is None or not e_deste_bruto(segundos, da_nota):
        return _sem("sem_tempo", na_live)
    if not do_video:
        return _sem("video_desconhecido", na_live)
    no_bruto = instante_no_bruto(na_live, do_video)
    if no_bruto is None:
        return _sem("removido", na_live)
    return _tempos(na_live, no_bruto, None)


def e_deste_bruto(segundos: float, trechos: Sequence[Trecho]) -> bool:
    """O tempo cabe no bruto feito de `trechos`?"""
    return segundos <= sum(acaba - comeca for comeca, acaba in trechos) + _ARREDONDAMENTO_SEG


def _sem(porque: MotivoSemTempo, na_live: float | None = None) -> dict:
    return _tempos(na_live, None, porque)


def _tempos(na_live: float | None, no_bruto: float | None, porque: MotivoSemTempo | None) -> dict:
    return {
        "momento_na_live_seg": na_live,
        "momento_no_bruto_seg": no_bruto,
        "sem_momento_no_bruto": porque,
    }
