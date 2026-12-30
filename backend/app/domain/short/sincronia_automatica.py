"""Quanto a webcam do short ainda está fora, pela medida da live (RN-88).

O short tem segundos, e o método boca x voz precisa de minutos: medido nele, o valor sai ao
acaso. A live já foi medida inteira. Daqui sai, para cada trecho do bruto que o short toca,
o que ela tem de atraso menos o que aquele bruto já corrigiu.

A partir de quanto se corrige está em `domain/compartilhado/atraso_da_webcam`, e vale também
para o bruto (RN-56): o que ele corrigiu, aqui já não falta.

Módulo puro. Tempos do bruto e da live; ``atraso_ms > 0`` = a boca aparece depois da voz.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from app.domain.compartilhado.atraso_da_webcam import (
    LIVE_INTEIRA_MINIMO_MS as LIVE_INTEIRA_MINIMO_MS,  # quem lê a regra do short a acha aqui
)
from app.domain.compartilhado.atraso_da_webcam import SOBRA_MINIMA_MS, obter_atraso_firme
from app.domain.compartilhado.tempo_da_live import Trecho

# Os tempos têm três casas: abaixo disto, duas bordas são a mesma.
_FOLGA_SEG = 0.002


class Situacao(StrEnum):
    CORRIGE = "corrige"
    NO_TEMPO = "no_tempo"
    JA_NO_BRUTO = "ja_no_bruto"
    POUCO = "pouco"
    AJUSTADO_NO_CORTE = "ajustado_no_corte"
    BRUTO_SEM_REGISTRO = "bruto_sem_registro"
    SEM_BRUTO = "sem_bruto"
    SEM_MEDIDA = "sem_medida"
    # Sem medida e sem o vídeo da live: não há mais como medir.
    SEM_LIVE = "sem_live"
    SEM_SINAL = "sem_sinal"
    FALHOU = "falhou"


class Degrau(Protocol):
    """`domain/projeto/sincronia_da_live.Degrau`: um agregado não importa outro (ADR-0015)."""

    @property
    def inicio_seg(self) -> float: ...
    @property
    def fim_seg(self) -> float: ...
    @property
    def atraso_ms(self) -> int: ...


@dataclass(frozen=True)
class TrechoDoBruto:
    """Um trecho da live no bruto.

    ``no_bruto_ms`` é o que o bruto sem os ms no registro corrigiu nele: um valor só, o do
    meio do trecho. ``live_inteira_ms`` é o atraso da live de ponta a ponta.
    """

    inicio_seg: float
    fim_seg: float
    no_bruto_ms: int = 0
    live_inteira_ms: int = 0


@dataclass(frozen=True)
class PedacoAtrasado:
    """De quando a quando, no tempo do bruto, a webcam anda `atraso_ms`."""

    inicio_seg: float
    fim_seg: float
    atraso_ms: int


@dataclass(frozen=True)
class PlanoAutomatico:
    situacao: Situacao
    # O maior dos pedaços; em `POUCO`, o que se mediu e não se corrige.
    atraso_ms: int = 0
    pedacos: tuple[PedacoAtrasado, ...] = ()


def planejar(
    janelas: Sequence[Trecho],
    trechos: Sequence[TrechoDoBruto],
    *,
    degraus: Sequence[Degrau] = (),
    corrigidos: Sequence[Trecho] | None,
    corrigidos_ms: Sequence[int] | None = None,
    do_operador: Sequence[Trecho],
) -> PlanoAutomatico:
    """O que falta corrigir no que o short toca.

    ``janelas`` no tempo do bruto. ``degraus`` são os medidos na live: um que comece no meio
    de um trecho vale só dali em diante, e o short acerta a sobra que o bruto deixou.
    ``corrigidos`` são os intervalos da live em que o bruto aplicou a correção dele; ``None`` =
    bruto sem esse registro. ``corrigidos_ms`` diz quanto, em cada um; ``None`` = bruto que só
    guardou onde, e vale o ``no_bruto_ms`` do trecho. ``do_operador``, os que ele decidiu à mão
    no corte (RN-64), inclusive "como está": ali o automático não entra.

    Exemplo: live 700 ms atrasada, short no segundo trecho do bruto:
        >>> trechos = [TrechoDoBruto(100, 110, 0, 700), TrechoDoBruto(120, 150, 0, 700)]
        >>> planejar([(12, 30)], trechos, corrigidos=[], do_operador=[]).pedacos
        (PedacoAtrasado(inicio_seg=12.0, fim_seg=30.0, atraso_ms=700),)
    """
    bordas = [*(corrigidos or []), *do_operador]
    bordas += [(d.inicio_seg, d.fim_seg) for d in degraus]
    achados: list[PedacoAtrasado] = []
    vistos: set[Situacao] = set()
    medido = 0
    comeco_no_bruto = 0.0
    for trecho in trechos:
        desloca = trecho.inicio_seg - comeco_no_bruto
        duracao = trecho.fim_seg - trecho.inicio_seg
        for ini, fim in janelas:
            de, ate = max(ini, comeco_no_bruto), min(fim, comeco_no_bruto + duracao)
            for a, b in _partir((de + desloca, ate + desloca), bordas):
                ponto = (a + b) / 2
                ja_andou = _obter_o_ja_corrigido(trecho, ponto, corrigidos, corrigidos_ms)
                atraso_ms, situacao = _decidir(trecho, ponto, degraus, ja_andou, do_operador)
                vistos.add(situacao)
                if situacao is Situacao.CORRIGE:
                    achados.append(PedacoAtrasado(a - desloca, b - desloca, atraso_ms))
                elif situacao is Situacao.POUCO:
                    medido = max(medido, atraso_ms, key=abs)
        comeco_no_bruto += duracao
    if achados:
        maior = max((p.atraso_ms for p in achados), key=abs)
        return PlanoAutomatico(Situacao.CORRIGE, maior, tuple(_juntar(achados)))
    motivos = (
        Situacao.BRUTO_SEM_REGISTRO,
        Situacao.AJUSTADO_NO_CORTE,
        Situacao.POUCO,
        Situacao.JA_NO_BRUTO,
    )
    situacao = next((m for m in motivos if m in vistos), Situacao.NO_TEMPO)
    return PlanoAutomatico(situacao, medido if situacao is Situacao.POUCO else 0)


def _obter_o_ja_corrigido(
    trecho: TrechoDoBruto,
    ponto: float,
    corrigidos: Sequence[Trecho] | None,
    corrigidos_ms: Sequence[int] | None,
) -> int | None:
    """Quanto o bruto já andou com a imagem neste ponto; ``None`` = ele não registrou."""
    if corrigidos is None:
        return None
    onde = next((i for i, (ini, fim) in enumerate(corrigidos) if ini <= ponto < fim), None)
    if onde is None:
        return 0
    return trecho.no_bruto_ms if corrigidos_ms is None else corrigidos_ms[onde]


def _decidir(
    trecho: TrechoDoBruto,
    ponto: float,
    degraus: Sequence[Degrau],
    ja_andou_ms: int | None,
    do_operador: Sequence[Trecho],
) -> tuple[int, Situacao]:
    if _dentro(ponto, do_operador):
        return 0, Situacao.AJUSTADO_NO_CORTE
    degrau_ms = next((d.atraso_ms for d in degraus if d.inicio_seg <= ponto < d.fim_seg), 0)
    if ja_andou_ms is None and (degrau_ms or trecho.no_bruto_ms):
        # Pode já estar corrigido: somar às cegas tiraria a boca do lugar.
        return 0, Situacao.BRUTO_SEM_REGISTRO
    inteira = trecho.live_inteira_ms
    firme = obter_atraso_firme(inteira)
    total = firme + degrau_ms - (ja_andou_ms or 0)
    if abs(total) >= SOBRA_MINIMA_MS:
        return total, Situacao.CORRIGE
    if inteira and not firme:
        return inteira, Situacao.POUCO
    return 0, Situacao.JA_NO_BRUTO if ja_andou_ms else Situacao.NO_TEMPO


def _partir(intervalo: Trecho, bordas_de: Sequence[Trecho]) -> list[Trecho]:
    """O intervalo dividido onde uma correção ou uma decisão do operador começa ou acaba."""
    ini, fim = intervalo
    if fim <= ini:
        return []
    dentro = {b for par in bordas_de for b in par if ini < b < fim}
    pontos = [ini, *sorted(dentro), fim]
    return list(zip(pontos, pontos[1:], strict=False))


def _dentro(ponto: float, intervalos: Sequence[Trecho]) -> bool:
    return any(ini <= ponto < fim for ini, fim in intervalos)


def _juntar(pedacos: list[PedacoAtrasado]) -> list[PedacoAtrasado]:
    """Vizinhos com o mesmo atraso viram um: é uma borda a menos no filtro."""
    juntos: list[PedacoAtrasado] = []
    for p in sorted(pedacos, key=lambda p: p.inicio_seg):
        ultimo = juntos[-1] if juntos else None
        if (
            ultimo
            and ultimo.atraso_ms == p.atraso_ms
            and p.inicio_seg - ultimo.fim_seg < _FOLGA_SEG
        ):
            juntos[-1] = PedacoAtrasado(
                ultimo.inicio_seg, max(ultimo.fim_seg, p.fim_seg), p.atraso_ms
            )
        else:
            juntos.append(p)
    return [
        PedacoAtrasado(round(p.inicio_seg, 3), round(p.fim_seg, 3), p.atraso_ms) for p in juntos
    ]
