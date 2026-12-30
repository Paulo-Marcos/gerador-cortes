"""O que os vídeos do próprio canal dizem sobre dia e hora de publicar (RN-86).

Cada vídeo vira um índice: as views dele em 28 dias sobre o normal do canal na época
(RN-68). Assim um vídeo antigo, de quando o canal era menor, pesa igual a um novo.

O que evita conclusão falsa:

  - **o dia é a amostra, e não o vídeo**: quatro cortes da mesma live, no mesmo bloco,
    sobem e caem juntos; contados um a um, fingiriam quatro provas;
  - **mediana**, porque um vídeo que estoura puxaria a média da faixa inteira;
  - **centro do canal**: num canal que cresce quase todo vídeo passa do normal da época
    dele, e toda faixa pareceria boa. A faixa se compara com o conjunto, medido na mesma
    unidade que ela (um valor por dia): régua diferente viraria diferença que não existe;
  - **intervalo**: a faixa só fica acima ou abaixo quando ele não toca o normal. Quanto
    mais faixas se olham, mais exigente ele fica, senão uma delas ganharia por sorte.

Só descreve: tema, título e duração também pesam. Sem I/O.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Hashable, Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from math import comb, sqrt
from statistics import median
from typing import TypeVar

from app.domain.publicacao.frente_ao_canal import VideoMedido, comparar_views

_Divisao = TypeVar("_Divisao")
_Faixa = TypeVar("_Faixa", bound=Hashable)

# Com menos de 6 dias nem o intervalo do menor ao maior valor chega a 95%; 8 dá folga
# para olhar várias faixas ao mesmo tempo.
MINIMO_DE_DIAS = 8
CHANCE_DE_ERRO = 0.05

# Da faixa mais fina à mais larga, em horas; todas dividem o dia.
LARGURAS = (1, 2, 4)
# A divisão mais fina vale quando ao menos esta parte da amostra cai em faixa cheia.
PARTE_EM_FAIXA_CHEIA = 0.8

HORAS_DO_DIA = 24
DIAS_UTEIS = (0, 1, 2, 3, 4)
FIM_DE_SEMANA = (5, 6)


class Situacao(StrEnum):
    SEM_DADO = "sem_dado"
    POUCOS_DADOS = "poucos_dados"
    SEM_DIFERENCA = "sem_diferenca"
    ACIMA = "acima"
    ABAIXO = "abaixo"


@dataclass(frozen=True)
class VideoNoHorario:
    """`no_ar_em` já no fuso do canal: é nele que "às 18h" quer dizer alguma coisa."""

    medido: VideoMedido
    no_ar_em: datetime


@dataclass(frozen=True)
class Resultado:
    """O desempenho de uma faixa em % sobre o conjunto; nulo sem amostra que baste."""

    situacao: Situacao
    videos: int
    dias: int
    diferenca: float | None = None
    minimo: float | None = None
    maximo: float | None = None


@dataclass(frozen=True)
class FaixaDeHora:
    """`fim` é exclusivo e vai até 24, como na referência do público.

    `horas_usadas` são as que tiveram vídeo: numa faixa larga, o resultado não fala das outras.
    """

    inicio: int
    fim: int
    resultado: Resultado
    horas_usadas: tuple[int, ...]


@dataclass(frozen=True)
class GrupoDeDias:
    """Um dia da semana (0 = segunda), ou vários juntos quando faltam vídeos."""

    dias_da_semana: tuple[int, ...]
    resultado: Resultado


@dataclass(frozen=True)
class DesempenhoPorHorario:
    """`sem_base` = vídeos fora da conta porque a época deles não tinha com o que comparar."""

    videos: int
    sem_base: int
    horas: tuple[FaixaDeHora, ...]
    dias: tuple[GrupoDeDias, ...]


@dataclass(frozen=True)
class _Indice:
    no_ar_em: datetime
    valor: float


def ler_desempenho(
    videos: Iterable[VideoNoHorario], canal: Sequence[VideoMedido]
) -> DesempenhoPorHorario:
    """O desempenho de UM formato por faixa de hora e por dia da semana.

    `canal` traz os vídeos medidos que servem de base, inclusive os de hora incerta: a
    hora não importa para saber o normal da época.
    """
    videos = list(videos)
    indices = _relativos_a_epoca(videos, canal)
    largura = _primeira_que_enche(LARGURAS, indices, lambda i, passo: i.no_ar_em.hour // passo)
    grupos = _primeira_que_enche(
        (tuple((dia,) for dia in range(7)), (DIAS_UTEIS, FIM_DE_SEMANA)), indices, _grupo_do_dia
    )
    horas = _resultados(indices, lambda i: i.no_ar_em.hour // largura)
    dias = _resultados(indices, lambda i: _grupo_do_dia(i, grupos))
    usadas = sorted({i.no_ar_em.hour for i in indices})
    return DesempenhoPorHorario(
        videos=len(indices),
        sem_base=len(videos) - len(indices),
        horas=tuple(
            FaixaDeHora(
                n * largura,
                (n + 1) * largura,
                horas.get(n, _SEM_DADO),
                tuple(hora for hora in usadas if hora // largura == n),
            )
            for n in range(HORAS_DO_DIA // largura)
        ),
        dias=tuple(GrupoDeDias(grupo, dias.get(grupo, _SEM_DADO)) for grupo in grupos),
    )


_SEM_DADO = Resultado(Situacao.SEM_DADO, videos=0, dias=0)


def _relativos_a_epoca(
    videos: Iterable[VideoNoHorario], canal: Sequence[VideoMedido]
) -> list[_Indice]:
    # O normal é o mesmo para todos os que foram ao ar no mesmo dia.
    normal: dict[date, float | None] = {}
    indices = []
    for video in videos:
        dia = video.medido.inicio
        if dia not in normal:
            normal[dia] = comparar_views(video.medido, canal).mediana
        if mediana := normal[dia]:
            indices.append(_Indice(video.no_ar_em, video.medido.views / mediana))
    # Metade dos vídeos sem view nenhuma: nada a comparar.
    return indices if _centro(i.valor for i in indices) else []


def _confianca(dias_por_faixa: Iterable[int]) -> float:
    """A chance de errar se reparte entre as faixas que serão julgadas."""
    return 1 - CHANCE_DE_ERRO / max(1, sum(n >= MINIMO_DE_DIAS for n in dias_por_faixa))


def _da_para_julgar(dias: int, confianca: float) -> bool:
    return dias >= MINIMO_DE_DIAS and intervalo_da_mediana(range(dias), confianca) is not None


def _grupo_do_dia(indice: _Indice, grupos: tuple[tuple[int, ...], ...]) -> tuple[int, ...]:
    return next(grupo for grupo in grupos if indice.no_ar_em.weekday() in grupo)


def _primeira_que_enche(
    divisoes: Sequence[_Divisao],
    indices: list[_Indice],
    faixa_de: Callable[[_Indice, _Divisao], Hashable],
) -> _Divisao:
    """A divisão mais fina em que quase toda a amostra cai em faixa com dias que bastem."""
    for divisao in divisoes:
        dias: dict[Hashable, set[date]] = defaultdict(set)
        for indice in indices:
            dias[faixa_de(indice, divisao)].add(indice.no_ar_em.date())
        tamanhos = [len(d) for d in dias.values()]
        confianca = _confianca(tamanhos)
        cheias = sum(n for n in tamanhos if _da_para_julgar(n, confianca))
        if cheias and cheias >= PARTE_EM_FAIXA_CHEIA * sum(tamanhos):
            return divisao
    return divisoes[-1]


def _resultados(
    indices: list[_Indice], faixa_de: Callable[[_Indice], _Faixa]
) -> dict[_Faixa, Resultado]:
    por_faixa: dict[_Faixa, dict[date, list[float]]] = defaultdict(lambda: defaultdict(list))
    for indice in indices:
        por_faixa[faixa_de(indice)][indice.no_ar_em.date()].append(indice.valor)
    confianca = _confianca(len(dias) for dias in por_faixa.values())
    centro = _centro(meio_do_dia(dia) for dias in por_faixa.values() for dia in dias.values())
    return {
        faixa: _resultado(list(dias.values()), centro, confianca)
        for faixa, dias in por_faixa.items()
    }


def _centro(valores: Iterable[float]) -> float:
    valores = list(valores)
    return median(valores) if valores else 0


def meio_do_dia(valores: Sequence[float]) -> float:
    """A mediana do dia; com número par, a média geométrica dos dois do meio.

    Views têm cauda longa: a média comum dos dois puxaria para cima o bloco de quatro
    vídeos, e ele ganharia do bloco de um sem render mais.

        >>> meio_do_dia([100, 400])
        200.0
        >>> meio_do_dia([900, 100, 300])
        300
    """
    ordenados = sorted(valores)
    antes, depois = ordenados[(len(ordenados) - 1) // 2], ordenados[len(ordenados) // 2]
    return antes if antes == depois else sqrt(antes * depois)


def _resultado(dias: list[list[float]], centro: float, confianca: float) -> Resultado:
    videos = sum(len(dia) for dia in dias)
    # O centro dos dias ainda pode ser zero, com poucos vídeos vistos.
    por_dia = sorted(meio_do_dia(dia) / centro for dia in dias) if centro else []
    intervalo = intervalo_da_mediana(por_dia, confianca) if len(dias) >= MINIMO_DE_DIAS else None
    if intervalo is None:
        return Resultado(Situacao.POUCOS_DADOS, videos, len(dias))
    minimo, maximo = intervalo
    if minimo > 1:
        situacao = Situacao.ACIMA
    elif maximo < 1:
        situacao = Situacao.ABAIXO
    else:
        situacao = Situacao.SEM_DIFERENCA
    return Resultado(
        situacao, videos, len(dias), _em_pct(median(por_dia)), _em_pct(minimo), _em_pct(maximo)
    )


def intervalo_da_mediana(
    ordenados: Sequence[float], confianca: float
) -> tuple[float, float] | None:
    """O intervalo exato da mediana, sem supor a forma da distribuição.

    Cada valor tem meia chance de cair de cada lado da mediana verdadeira; contar quantos
    caem é a binomial. `None` quando nem do menor ao maior chega à confiança pedida.

        >>> intervalo_da_mediana([1, 2, 3, 4, 5, 6, 7, 8], 0.95)
        (1, 8)
        >>> intervalo_da_mediana([1, 2, 3, 4, 5, 6, 7, 8, 9], 0.95)
        (2, 8)
        >>> intervalo_da_mediana([1, 2, 3, 4, 5], 0.95) is None
        True
    """
    n = len(ordenados)
    fora = 0.0
    descartados = 0
    while descartados < n // 2:
        fora += 2 * comb(n, descartados) / 2**n
        if fora > 1 - confianca:
            break
        descartados += 1
    if not descartados:
        return None
    return ordenados[descartados - 1], ordenados[n - descartados]


def _em_pct(indice: float) -> float:
    return round((indice - 1) * 100, 1)
