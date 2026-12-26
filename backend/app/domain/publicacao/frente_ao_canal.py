"""Cada vídeo frente ao que era normal no canal quando ele foi ao ar (RN-68).

"Normal" é a mediana dos vídeos parecidos publicados antes dele, todos medidos na
mesma idade (RN-65). Só descreve: estar acima ou abaixo não diz por quê. Sem I/O.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum
from statistics import median
from typing import TypeVar

from app.domain.publicacao.youtube_stats import bucket_duracao

_Valor = TypeVar("_Valor")

# O canal muda de tamanho: a referência é a época do vídeo, e não o histórico inteiro,
# que faria os antigos parecerem ruins e os novos, bons.
DIAS_DA_BASE = 90
# Época com poucos vídeos: volta até um ano para juntar o mínimo.
DIAS_DA_BASE_ESTENDIDA = 365
MINIMO_DA_BASE = 20

# Até onde o YouTube trata um vídeo vertical como short.
DURACAO_MAXIMA_DO_SHORT_SEG = 180


class TipoDeVideo(StrEnum):
    CORTE = "corte"
    SHORT = "short"


@dataclass(frozen=True)
class VideoMedido:
    tipo: TipoDeVideo
    duracao_seg: float
    inicio: date
    views: int
    retencao_pct: float | None


@dataclass(frozen=True)
class Comparacao:
    """`mediana` nula = ainda sem base; `faltam` diz quantos vídeos completariam a base."""

    valor: float
    mediana: float | None
    diferenca: float | None
    base: int
    base_desde: date | None
    faltam: int


def tipo_pela_duracao(duracao_seg: float) -> TipoDeVideo:
    """O palpite para o vídeo que o app não publicou: até 3 minutos, short.

    >>> tipo_pela_duracao(180).value, tipo_pela_duracao(181).value
    ('short', 'corte')
    """
    curto = duracao_seg <= DURACAO_MAXIMA_DO_SHORT_SEG
    return TipoDeVideo.SHORT if curto else TipoDeVideo.CORTE


def comparar_views(video: VideoMedido, canal: Iterable[VideoMedido]) -> Comparacao:
    """As views do vídeo contra as dos anteriores do mesmo tipo; diferença em %."""
    base = base_da_epoca(video.inicio, [(v.inicio, v.views) for v in canal if v.tipo == video.tipo])
    comparacao = _comparar(video.views, base)
    if not comparacao.mediana:
        # Não há "por cento acima" de zero.
        return comparacao
    pct = (video.views / comparacao.mediana - 1) * 100
    return _com_diferenca(comparacao, pct)


def comparar_retencao(video: VideoMedido, canal: Iterable[VideoMedido]) -> Comparacao | None:
    """A retenção contra a dos anteriores de duração parecida; diferença em pontos.

    `None` para o vídeo sem público: não há retenção a comparar.
    """
    if video.retencao_pct is None:
        return None
    parecidos = [
        (v.inicio, v.retencao_pct)
        for v in canal
        if v.retencao_pct is not None and faixa_de_duracao(v) == faixa_de_duracao(video)
    ]
    comparacao = _comparar(video.retencao_pct, base_da_epoca(video.inicio, parecidos))
    if comparacao.mediana is None:
        return comparacao
    return _com_diferenca(comparacao, video.retencao_pct - comparacao.mediana)


def faixa_de_duracao(video: VideoMedido) -> tuple[TipoDeVideo, str]:
    """O que conta como duração parecida; os shorts são uma faixa só."""
    if video.tipo is TipoDeVideo.SHORT:
        return video.tipo, ""
    return video.tipo, bucket_duracao(video.duracao_seg)


def base_da_epoca(dia: date, valores: list[tuple[date, _Valor]]) -> list[tuple[date, _Valor]]:
    """Os valores de antes do dia que servem de referência."""

    def desde(dias: int) -> list[tuple[date, _Valor]]:
        return [(d, v) for d, v in valores if dia - timedelta(days=dias) <= d < dia]

    da_epoca = desde(DIAS_DA_BASE)
    if len(da_epoca) >= MINIMO_DA_BASE:
        return da_epoca
    do_ano = desde(DIAS_DA_BASE_ESTENDIDA)
    dias = sorted((d for d, _ in do_ano), reverse=True)[:MINIMO_DA_BASE]
    # O dia do último a entrar vale inteiro: escolher entre os do mesmo dia mudaria o normal.
    return [(d, v) for d, v in do_ano if d >= dias[-1]] if dias else []


def _comparar(valor: float, base: Sequence[tuple[date, float]]) -> Comparacao:
    faltam = max(0, MINIMO_DA_BASE - len(base))
    return Comparacao(
        valor=valor,
        mediana=None if faltam else median(v for _, v in base),
        diferenca=None,
        base=len(base),
        base_desde=min((d for d, _ in base), default=None),
        faltam=faltam,
    )


def _com_diferenca(c: Comparacao, diferenca: float) -> Comparacao:
    return Comparacao(c.valor, c.mediana, round(diferenca, 1), c.base, c.base_desde, c.faltam)
