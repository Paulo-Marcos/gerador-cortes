"""O ajuste de sincronia que o operador faz numa PARTE do corte (RN-64).

A live às vezes dessincroniza só por um pedaço: antes e depois dele, boca e voz batem.
O ajuste do corte inteiro (`audio_offset_ms`) não serve, porque estraga o que está certo.
Aqui o operador diz de onde até onde, quanto, e o que está atrasado.

## O que anda é a imagem

A voz é a régua do corte: é dela que saem a transcrição, a legenda e os shorts. Mover a
voz numa parte repete um pedaço de fala numa borda e engole outro na outra. Mover a
imagem deixa a voz contínua, e a borda vira um salto de imagem do tamanho do atraso.

## Convenções

- Tempo da LIVE, como os desvios: mexer na borda do corte não desloca a parte.
- ``atraso_ms > 0``: a imagem está atrasada, e a parte mostra no instante ``t`` o quadro de
  ``t + atraso``. Para o ouvido é o mesmo que atrasar a voz: o sinal do ajuste inteiro.
- ``atraso_ms == 0``: a parte sai como está na live. É assim que se desliga uma correção
  automática, e por isso vale para a imagem toda, seja qual for o alvo gravado.
- O número da parte é o TOTAL dela: não se soma ao ajuste do corte inteiro.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from math import isfinite
from typing import Any, Literal, get_args

from app.domain.compartilhado.erros import PedidoInvalido
from app.domain.compartilhado.time_convert import seg_to_hms

Alvo = Literal["webcam", "tela", "imagem"]

ATRASO_MAXIMO_MS = 10_000  # o mesmo teto do ajuste do corte inteiro
DURACAO_MINIMA_SEG = 0.5
# Cada parte é mais uma leitura da fonte na linha do ffmpeg, e o `cmd` do Windows corta a
# linha em 8191 caracteres.
PARTES_MAXIMAS = 20


@dataclass(frozen=True)
class ParteDaSincronia:
    inicio_seg: float
    fim_seg: float
    atraso_ms: int
    alvo: Alvo


@dataclass(frozen=True)
class Pedaco:
    """Um intervalo da live em que o bruto mostra outro instante da imagem."""

    inicio_seg: float
    fim_seg: float
    atraso_ms: int
    alvo: Alvo


def ler_partes(coluna: Any) -> list[ParteDaSincronia]:
    """As partes gravadas, em ordem. Coluna vazia, ausente ou ilegível é "nenhuma"."""
    try:
        dados = json.loads(coluna) if isinstance(coluna, str) and coluna.strip() else []
        return sorted((_ler_parte(d) for d in dados), key=lambda p: p.inicio_seg)
    except (KeyError, TypeError, ValueError):
        return []


def validar_partes(dados: list[dict[str, Any]]) -> list[ParteDaSincronia]:
    """As partes do pedido, em ordem; `PedidoInvalido` diz ao operador o que não cabe."""
    try:
        partes = sorted((_ler_parte(d) for d in dados), key=lambda p: p.inicio_seg)
    except (KeyError, TypeError, ValueError) as erro:
        raise PedidoInvalido("Parte da sincronia ilegível.") from erro
    if len(partes) > PARTES_MAXIMAS:
        raise PedidoInvalido(f"Um corte aceita até {PARTES_MAXIMAS} partes de sincronia.")
    for parte in partes:
        if parte.fim_seg - parte.inicio_seg < DURACAO_MINIMA_SEG:
            raise PedidoInvalido(
                f"A parte da sincronia em {seg_to_hms(parte.inicio_seg)} precisa terminar "
                "pelo menos meio segundo depois de começar."
            )
        if abs(parte.atraso_ms) > ATRASO_MAXIMO_MS:
            raise PedidoInvalido("O ajuste de uma parte vai até 10 segundos.")
    for antes, depois in zip(partes, partes[1:], strict=False):
        if depois.inicio_seg < antes.fim_seg:
            raise PedidoInvalido(
                f"Duas partes da sincronia se cruzam em {seg_to_hms(depois.inicio_seg)}."
            )
    return partes


def gravar_partes(partes: list[ParteDaSincronia]) -> str:
    return json.dumps([asdict(p) for p in partes])


def recortar_partes(
    partes: list[ParteDaSincronia], inicio_seg: float, fim_seg: float
) -> list[ParteDaSincronia]:
    """O que das partes cai no intervalo; a que cruza a borda é cortada nela."""
    recortadas = []
    for parte in partes:
        inicio, fim = max(parte.inicio_seg, inicio_seg), min(parte.fim_seg, fim_seg)
        if fim > inicio:
            recortadas.append(ParteDaSincronia(inicio, fim, parte.atraso_ms, parte.alvo))
    return recortadas


def recortar_nos_trechos(
    partes: list[ParteDaSincronia], trechos: list[tuple[float, float]]
) -> list[ParteDaSincronia]:
    """As partes que o bruto mostra, na ordem dos trechos dele."""
    return [p for inicio, fim in trechos for p in recortar_partes(partes, inicio, fim)]


def planejar_trecho(
    trecho: tuple[float, float],
    partes: list[ParteDaSincronia],
    *,
    atraso_automatico_ms: int,
    ajuste_inteiro_ms: int,
) -> list[Pedaco]:
    """Que imagem mostrar em cada pedaço de um trecho do bruto.

    A parte do operador vence no intervalo dela; no resto do trecho vale a correção
    automática da webcam. O ajuste do corte inteiro move a voz do bruto depois, então a
    imagem da parte anda só o que falta para o total dela.

    Exemplo: câmera com 700 ms medidos no trecho, e o operador desligou de 10 a 12 s:
        >>> desligada = [ParteDaSincronia(10.0, 12.0, 0, "webcam")]
        >>> [
        ...     (p.inicio_seg, p.fim_seg, p.atraso_ms)
        ...     for p in planejar_trecho(
        ...         (5.0, 20.0), desligada, atraso_automatico_ms=700, ajuste_inteiro_ms=0
        ...     )
        ... ]
        [(5.0, 10.0, 700), (12.0, 20.0, 700)]
    """
    inicio, fim = trecho
    pedacos: list[Pedaco] = []
    cursor = inicio
    for parte in recortar_partes(partes, inicio, fim):
        pedacos.append(Pedaco(cursor, parte.inicio_seg, atraso_automatico_ms, "webcam"))
        alvo: Alvo = parte.alvo if parte.atraso_ms else "imagem"
        falta_ms = parte.atraso_ms - ajuste_inteiro_ms
        pedacos.append(Pedaco(parte.inicio_seg, parte.fim_seg, falta_ms, alvo))
        cursor = parte.fim_seg
    pedacos.append(Pedaco(cursor, fim, atraso_automatico_ms, "webcam"))
    return [p for p in pedacos if p.atraso_ms and p.fim_seg > p.inicio_seg]


def _ler_parte(dados: dict[str, Any]) -> ParteDaSincronia:
    if dados["alvo"] not in get_args(Alvo):
        raise ValueError(f"alvo desconhecido: {dados['alvo']!r}")
    if not (isfinite(float(dados["inicio_seg"])) and isfinite(float(dados["fim_seg"]))):
        raise ValueError("tempo que não é número")
    return ParteDaSincronia(
        round(float(dados["inicio_seg"]), 3),
        round(float(dados["fim_seg"]), 3),
        int(dados["atraso_ms"]),
        dados["alvo"],
    )
