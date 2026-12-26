"""A curva de retenção de um vídeo: quanto do público seguia assistindo em cada ponto (RN-70).

O YouTube devolve o vídeo em 100 pontos, cada um valendo 1% da duração. Por isso as marcas
são trechos, e nunca o segundo exato. Só descreve: a queda não diz por que saíram. Sem I/O.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from itertools import accumulate
from math import sqrt
from statistics import median

from app.domain.publicacao.frente_ao_canal import (
    MINIMO_DA_BASE,
    TipoDeVideo,
    VideoMedido,
    base_da_epoca,
    faixa_de_duracao,
)

_Trecho = tuple[int, int]

PONTOS_DA_CURVA = 100

# Com menos gente que isto, uma pessoa sozinha mexe mais de 1 ponto na curva.
MINIMO_DE_VIEWS = 100

# Até onde vai a abertura, em que todo vídeo perde público.
ABERTURA_SEG = {TipoDeVideo.CORTE: 30, TipoDeVideo.SHORT: 3}

MAXIMO_DE_MARCAS = 3

# No fim todo mundo sai: a queda dali não diz nada sobre o vídeo.
_PONTOS_DO_FIM = 5

_PASSOS_DA_QUEDA = 3
_QUEDA_MINIMA = 0.03
# E tem de ser mais rápida que o ritmo em que aquele vídeo já vinha perdendo.
_VEZES_O_RITMO = 2

_PASSOS_DO_TRECHO_QUE_SEGURA = 5
_PERDA_DE_QUEM_SEGURA = 0.01

# Quantos desvios do acaso a perda precisa passar. São cerca de 90 trechos olhados por
# vídeo: com menos folga, quase todo vídeo de pouco público ganharia marcas falsas.
_DESVIOS = 4


@dataclass(frozen=True)
class CurvaDoVideo:
    """`pontos`: a fração do público em cada 1% do vídeo; passa de 1 onde houve volta."""

    video: VideoMedido
    pontos: tuple[float, ...]


@dataclass(frozen=True)
class CurvaNormal:
    """`pontos` nulo = ainda sem base; `faltam` diz quantas curvas a completariam."""

    pontos: tuple[float, ...] | None
    base: int
    base_desde: date | None
    faltam: int


@dataclass(frozen=True)
class Abertura:
    segundo: int
    ficaram: float
    normal: float | None


@dataclass(frozen=True)
class Marca:
    """Um trecho do vídeo e quanto o público variou nele (negativo = saíram)."""

    inicio_seg: float
    fim_seg: float
    variacao: float


@dataclass(frozen=True)
class Marcas:
    quedas: tuple[Marca, ...]
    seguram: tuple[Marca, ...]


def tem_publico_para_ler(views: int) -> bool:
    """
    >>> tem_publico_para_ler(99), tem_publico_para_ler(100)
    (False, True)
    """
    return views >= MINIMO_DE_VIEWS


def curva_normal(video: VideoMedido, canal: Iterable[CurvaDoVideo]) -> CurvaNormal:
    """A mediana, ponto a ponto, das curvas parecidas da época do vídeo (a base da RN-68)."""
    parecidas = [
        (c.video.inicio, c.pontos)
        for c in canal
        if tem_publico_para_ler(c.video.views)
        and faixa_de_duracao(c.video) == faixa_de_duracao(video)
    ]
    base = base_da_epoca(video.inicio, parecidas)
    faltam = max(0, MINIMO_DA_BASE - len(base))
    return CurvaNormal(
        pontos=None
        if faltam
        else tuple(median(ponto) for ponto in zip(*(p for _, p in base), strict=True)),
        base=len(base),
        base_desde=min((dia for dia, _ in base), default=None),
        faltam=faltam,
    )


def ler_abertura(curva: CurvaDoVideo, normal: CurvaNormal) -> Abertura:
    """Quanto do público passou da abertura, no vídeo e no normal do canal."""
    segundo = ABERTURA_SEG[curva.video.tipo]
    ponto = _ponto_da_abertura(curva.video)
    return Abertura(
        segundo=segundo,
        ficaram=curva.pontos[ponto],
        normal=normal.pontos[ponto] if normal.pontos else None,
    )


def marcar(curva: CurvaDoVideo) -> Marcas:
    """As maiores quedas e os trechos que seguram, entre a abertura e o fim do vídeo."""
    primeiro = _ponto_da_abertura(curva.video)
    miolo = curva.pontos[primeiro:-_PONTOS_DO_FIM]
    if len(miolo) <= _PASSOS_DO_TRECHO_QUE_SEGURA:
        return Marcas((), ())
    ritmo = _Ritmo.medir(miolo, curva.video.views)

    def marca(de: int, ate: int, pontos: Sequence[float]) -> Marca:
        por_ponto = curva.video.duracao_seg / PONTOS_DA_CURVA
        return Marca(
            inicio_seg=round((primeiro + de) * por_ponto, 1),
            fim_seg=round((primeiro + ate + 1) * por_ponto, 1),
            variacao=round(pontos[ate] - pontos[de], 3),
        )

    # Onde o público volta para rever, a curva sobe e depois retorna: isso não é gente
    # saindo. Queda é só o que leva abaixo do menor nível já visto.
    piso = list(accumulate(miolo, min))
    quedas = _maiores(_quedas(piso, ritmo), tamanho=lambda de, ate: piso[de] - piso[ate])
    seguram = _maiores(_que_seguram(miolo, ritmo), tamanho=lambda de, ate: ate - de)
    return Marcas(
        quedas=tuple(marca(*trecho, piso) for trecho in quedas),
        seguram=tuple(marca(*trecho, miolo) for trecho in seguram),
    )


def _ponto_da_abertura(video: VideoMedido) -> int:
    """O ponto que contém o segundo final da abertura."""
    ponto = int(ABERTURA_SEG[video.tipo] / max(video.duracao_seg, 1) * PONTOS_DA_CURVA)
    return min(ponto, PONTOS_DA_CURVA - 1)


@dataclass(frozen=True)
class _Ritmo:
    """A que passo o vídeo perde público, e o quanto essa conta oscila só por acaso."""

    saem_por_ponto: float
    publico: int

    @classmethod
    def medir(cls, pontos: Sequence[float], publico: int) -> _Ritmo:
        ficou = pontos[-1] / pontos[0] if pontos[0] > 0 else 1.0
        saem = 1 - min(max(ficou, 0.0), 1.0) ** (1 / (len(pontos) - 1))
        return cls(saem_por_ponto=saem, publico=publico)

    def perda_esperada(self, de_quantos: float, passos: int) -> float:
        return de_quantos * (1 - (1 - self.saem_por_ponto) ** passos)

    def acaso(self, perda: float) -> float:
        return _DESVIOS * sqrt(perda / self.publico)


def _quedas(pontos: Sequence[float], ritmo: _Ritmo) -> list[_Trecho]:
    trechos = []
    for de in range(len(pontos) - _PASSOS_DA_QUEDA):
        ate = de + _PASSOS_DA_QUEDA
        esperada = ritmo.perda_esperada(pontos[de], _PASSOS_DA_QUEDA)
        minimo = max(_QUEDA_MINIMA, _VEZES_O_RITMO * esperada, esperada + ritmo.acaso(esperada))
        # O arredondamento é o do ponto flutuante: 0,60 - 0,57 dá 0,0299...
        if round(pontos[de] - pontos[ate], 6) >= minimo:
            trechos.append(_sem_as_pontas_paradas(pontos, de, ate))
    return trechos


def _sem_as_pontas_paradas(pontos: Sequence[float], de: int, ate: int) -> _Trecho:
    while pontos[de] <= pontos[de + 1]:
        de += 1
    while pontos[ate] >= pontos[ate - 1]:
        ate -= 1
    return de, ate


def _que_seguram(pontos: Sequence[float], ritmo: _Ritmo) -> list[_Trecho]:
    """De cada ponto, até onde o público quase não diminuiu, quando o ritmo do vídeo
    faria esperar uma perda que o acaso não explica."""
    trechos = []
    for de in range(len(pontos)):
        ate = de
        while ate + 1 < len(pontos) and pontos[de] - pontos[ate + 1] <= _PERDA_DE_QUEM_SEGURA:
            ate += 1
        passos = ate - de
        esperada = ritmo.perda_esperada(pontos[de], passos)
        perda = pontos[de] - pontos[ate]
        if passos >= _PASSOS_DO_TRECHO_QUE_SEGURA and perda <= esperada - ritmo.acaso(esperada):
            trechos.append((de, ate))
    return trechos


def _maiores(trechos: list[_Trecho], *, tamanho: Callable[[int, int], float]) -> list[_Trecho]:
    """Os maiores que não se sobrepõem, na ordem do vídeo."""
    escolhidos: list[_Trecho] = []
    for de, ate in sorted(trechos, key=lambda t: tamanho(*t), reverse=True):
        if len(escolhidos) == MAXIMO_DE_MARCAS:
            break
        if all(ate <= outro_de or de >= outro_ate for outro_de, outro_ate in escolhidos):
            escolhidos.append((de, ate))
    return sorted(escolhidos)
