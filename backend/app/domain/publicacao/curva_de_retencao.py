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
    # Quanto a base tinha no fim da abertura. Sem ela, vale a curva: a mesma coisa quando
    # todos têm a duração do vídeo.
    abertura: float | None = None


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
        (c.video.inicio, c)
        for c in canal
        if tem_publico_para_ler(c.video.views)
        and faixa_de_duracao(c.video) == faixa_de_duracao(video)
    ]
    base = base_da_epoca(video.inicio, parecidas)
    faltam = max(0, MINIMO_DA_BASE - len(base))
    curvas = [c for _, c in base]
    return CurvaNormal(
        pontos=None
        if faltam
        else tuple(median(ponto) for ponto in zip(*(c.pontos for c in curvas), strict=True)),
        base=len(base),
        base_desde=min((dia for dia, _ in base), default=None),
        faltam=faltam,
        # Cada curva no ponto dela: 3 segundos são 15% de um short de 20 s e 2% de um de 150 s.
        abertura=None if faltam else median(c.pontos[_ponto_da_abertura(c.video)] for c in curvas),
    )


def ler_abertura(curva: CurvaDoVideo, normal: CurvaNormal) -> Abertura:
    """Quanto do público passou da abertura, no vídeo e no normal do canal."""
    ponto = _ponto_da_abertura(curva.video)
    normal_ali = normal.abertura
    if normal_ali is None and normal.pontos:
        normal_ali = normal.pontos[ponto]
    return Abertura(
        segundo=ABERTURA_SEG[curva.video.tipo], ficaram=curva.pontos[ponto], normal=normal_ali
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
    todas = _quedas(piso, ritmo)
    quedas = _maiores(todas, tamanho=lambda de, ate: piso[de] - piso[ate])
    seguram = _maiores(
        _fora_das_quedas(_que_seguram(miolo, ritmo), todas), tamanho=lambda de, ate: ate - de
    )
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
        # Uma pessoa, no mínimo: com o fim em zero, o ritmo esperado seria perder todo mundo.
        fim = max(pontos[-1], 1 / publico)
        ficou = fim / pontos[0] if pontos[0] > 0 else 1.0
        saem = 1 - min(max(ficou, 0.0), 1.0) ** (1 / (len(pontos) - 1))
        return cls(saem_por_ponto=saem, publico=publico)

    def perda_esperada(self, de_quantos: float, passos: int) -> float:
        return de_quantos * (1 - (1 - self.saem_por_ponto) ** passos)

    def acaso(self, perda: float) -> float:
        return _DESVIOS * sqrt(perda / self.publico)


def _quedas(pontos: Sequence[float], ritmo: _Ritmo) -> list[_Trecho]:
    """Os trechos em que o público cai mais que o ritmo; a queda longa é um trecho só."""
    trechos = []
    for de in range(len(pontos) - _PASSOS_DA_QUEDA):
        ate = de + _PASSOS_DA_QUEDA
        esperada = ritmo.perda_esperada(pontos[de], _PASSOS_DA_QUEDA)
        minimo = max(_QUEDA_MINIMA, _VEZES_O_RITMO * esperada, esperada + ritmo.acaso(esperada))
        if _perda(pontos, de, ate) >= minimo:
            trechos.append((de, ate))
    quedas = [_so_a_queda(pontos, ritmo, *trecho) for trecho in _juntar(trechos)]
    # O aparo das pontas pode deixar menos que o mínimo.
    return [queda for queda in quedas if _perda(pontos, *queda) >= _QUEDA_MINIMA]


def _perda(pontos: Sequence[float], de: int, ate: int) -> float:
    """Arredondada por causa do ponto flutuante: 0,60 - 0,57 dá 0,0299..."""
    return round(pontos[de] - pontos[ate], 6)


def _so_a_queda(pontos: Sequence[float], ritmo: _Ritmo, inicio: int, fim: int) -> _Trecho:
    """Tira das pontas os passos no ritmo normal, sem ficar menor que a janela da medida."""

    def no_ritmo(passo: int) -> bool:
        return _perda(pontos, passo, passo + 1) <= ritmo.perda_esperada(pontos[passo], 1)

    de, ate = inicio, fim
    while ate - de > 1 and no_ritmo(ate - 1):
        ate -= 1
    while ate - de > 1 and no_ritmo(de):
        de += 1
    de = max(inicio, min(de, ate - _PASSOS_DA_QUEDA))
    while pontos[de] <= pontos[de + 1]:
        de += 1
    return de, ate


def _que_seguram(pontos: Sequence[float], ritmo: _Ritmo) -> list[_Trecho]:
    """De cada ponto, até onde o público quase não diminuiu, quando o ritmo do vídeo
    faria esperar uma perda que o acaso não explica."""
    trechos = []
    for de in range(len(pontos)):
        ate = de
        while ate + 1 < len(pontos) and _perda(pontos, de, ate + 1) <= _PERDA_DE_QUEM_SEGURA:
            ate += 1
        passos = ate - de
        esperada = ritmo.perda_esperada(pontos[de], passos)
        perda = pontos[de] - pontos[ate]
        if passos >= _PASSOS_DO_TRECHO_QUE_SEGURA and perda <= esperada - ritmo.acaso(esperada):
            trechos.append((de, ate))
    return [_so_o_que_segura(pontos, ritmo, *t) for t in _emendar(pontos, ritmo, _juntar(trechos))]


def _emendar(pontos: Sequence[float], ritmo: _Ritmo, trechos: list[_Trecho]) -> list[_Trecho]:
    """Dois trechos separados por um passo que o acaso explica são o mesmo trecho."""
    emendados = trechos[:1]
    for de, ate in trechos[1:]:
        inicio, fim = emendados[-1]
        esperada = ritmo.perda_esperada(pontos[fim], 1)
        if de == fim + 1 and _perda(pontos, fim, de) <= esperada + ritmo.acaso(esperada):
            emendados[-1] = (inicio, ate)
        else:
            emendados.append((de, ate))
    return emendados


def _so_o_que_segura(pontos: Sequence[float], ritmo: _Ritmo, de: int, ate: int) -> _Trecho:
    """Tira das pontas os passos em que o público já saía no ritmo do vídeo."""

    def saindo(passo: int) -> bool:
        return _perda(pontos, passo, passo + 1) >= ritmo.perda_esperada(pontos[passo], 1) > 0

    while ate - de > _PASSOS_DO_TRECHO_QUE_SEGURA and saindo(de):
        de += 1
    while ate - de > _PASSOS_DO_TRECHO_QUE_SEGURA and saindo(ate - 1):
        ate -= 1
    return de, ate


def _fora_das_quedas(trechos: list[_Trecho], quedas: list[_Trecho]) -> list[_Trecho]:
    """A marca da queda começa um pouco antes dela: o que segura termina ali."""
    for inicio, fim in quedas:
        trechos = [
            parte
            for de, ate in trechos
            for parte in ((de, min(ate, inicio - 1)), (max(de, fim + 1), ate))
            if parte[1] - parte[0] >= _PASSOS_DO_TRECHO_QUE_SEGURA
        ]
    return trechos


def _juntar(trechos: list[_Trecho]) -> list[_Trecho]:
    """Os que se encostam viram um: o trecho longo é uma marca só, com o tamanho inteiro."""
    juntos: list[_Trecho] = []
    for de, ate in trechos:
        if juntos and de <= juntos[-1][1]:
            juntos[-1] = (juntos[-1][0], max(ate, juntos[-1][1]))
        else:
            juntos.append((de, ate))
    return juntos


def _maiores(trechos: list[_Trecho], *, tamanho: Callable[[int, int], float]) -> list[_Trecho]:
    """Os maiores, na ordem do vídeo."""
    return sorted(sorted(trechos, key=lambda t: tamanho(*t), reverse=True)[:MAXIMO_DE_MARCAS])
