"""O que a IA escolheu nos pontos da fala, conferido antes de virar capítulo (RN-74).

Nada aqui conserta por palpite: ponto que não existe, fora de ordem ou depois do fim do vídeo
derruba a lista inteira, porque uma lista em que a IA errou um lugar não garante os outros.

Módulo puro. Os tempos são os do vídeo que a fala lida descreve.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import Any, TypeGuard

from app.domain.compartilhado.erros import PedidoInvalido
from app.domain.compartilhado.tempo_da_live import Trecho, para_live
from app.domain.corte.capitulos import (
    DURACAO_MINIMA_SEG,
    MINIMO_DE_CAPITULOS,
    Capitulo,
    CapituloNaLive,
    segundos_do_tempo,
    sem_os_curtos,
)
from app.domain.corte.pontos_da_fala import Ponto

# O primeiro capítulo cobre desde o 00:00. Mais fala que isto antes dele é um assunto sem nome.
_ABERTURA_SEG = 30.0
# O horário colado à mão vale a fala mais perto dele; mais longe que isto, não é dela.
_PERTO_DA_FALA_SEG = 15.0


class CapitulosRecusados(PedidoInvalido):
    """A lista não serve; a mensagem diz por quê, para a tela."""


@dataclass(frozen=True)
class Marca:
    """Onde o capítulo começa, sem arredondar: o segundo inteiro é só da linha escrita."""

    inicio_seg: float
    titulo: str


def ler_capitulos(
    chapters: Any, pontos: Sequence[Ponto], fim: float, *, colado: bool = False
) -> list[Marca]:
    """Os `chapters` da resposta, nos segundos da fala; vazio = o corte não pede capítulos.

    O formato antigo (`inicio`) vale quando é a marca de um ponto que a IA leu. O `colado` à
    mão veio de um pedido que não tinha pontos: vale a fala mais perto do horário.
    """
    if not chapters:
        return []
    if not isinstance(chapters, list):
        raise CapitulosRecusados("a resposta não trouxe uma lista de capítulos")
    marcas = [
        Marca(_inicio(item, pontos, primeiro=i == 0, colado=colado), _titulo(item))
        for i, item in enumerate(chapters)
    ]
    return conferir(marcas, fim)


def conferir(marcas: Sequence[Marca], fim: float) -> list[Marca]:
    """As marcas que o YouTube mostra; o que ele recusaria é recusado ou some antes.

    O capítulo de menos de 10 s se junta ao vizinho. Sobrando menos de 3, não há lista.
    """
    if any(depois.inicio_seg <= antes.inicio_seg for antes, depois in pairwise(marcas)):
        raise CapitulosRecusados("os capítulos vieram fora de ordem")
    if marcas and marcas[-1].inicio_seg >= fim:
        raise CapitulosRecusados(f'"{marcas[-1].titulo}" começaria depois do fim do vídeo')
    if marcas and marcas[0].inicio_seg > _ABERTURA_SEG:
        raise CapitulosRecusados("o começo do vídeo ficou sem capítulo")
    ficam = sem_os_curtos([m.inicio_seg for m in marcas], fim)
    if len(ficam) < MINIMO_DE_CAPITULOS:
        return []
    return [
        Marca(marcas[i].inicio_seg if n else 0.0, marcas[i].titulo) for n, i in enumerate(ficam)
    ]


def ler_lugares(resposta: Any, quantos: int, pontos: Sequence[Ponto]) -> dict[int, float]:
    """Onde a IA achou cada capítulo que já tinha título, pela posição dele na lista.

    O que ela diz não ter achado fica de fora.
    """
    itens = resposta.get("capitulos") if isinstance(resposta, dict) else None
    if not isinstance(itens, list) or not itens:
        raise CapitulosRecusados("a resposta não disse onde os capítulos começam")
    lugares: dict[int, float] = {}
    for item in itens:
        numero = item.get("capitulo") if isinstance(item, dict) else None
        if not _e_inteiro(numero) or not 1 <= numero <= quantos or numero - 1 in lugares:
            raise CapitulosRecusados("a resposta trouxe um capítulo que não está na lista")
        if item.get("ponto") is not None:
            lugares[numero - 1] = _do_ponto(item["ponto"], pontos)
    return lugares


def linhas_firmes(capitulos: Sequence[Capitulo], fim: float) -> set[int]:
    """As linhas que já servem: a maior sequência que o YouTube aceitaria como está.

    É o que não se troca ao consertar uma lista em que só uma linha está torta.
    """
    melhor: list[list[int]] = []
    for i, capitulo in enumerate(capitulos):
        if fim - capitulo.inicio_seg < DURACAO_MINIMA_SEG:
            melhor.append([])
            continue
        antes = [
            cadeia
            for j, cadeia in enumerate(melhor)
            if cadeia and capitulo.inicio_seg - capitulos[j].inicio_seg >= DURACAO_MINIMA_SEG
        ]
        melhor.append([*max(antes, key=len, default=[]), i])
    return set(max(melhor, key=len, default=[]))


def prender_as_marcas(marcas: Sequence[Marca], trechos: Sequence[Trecho]) -> list[CapituloNaLive]:
    """O que cada marca cobre na live, com as frações de segundo que a linha escrita perde."""
    fim = sum(acaba - comeca for comeca, acaba in trechos)
    bordas = [0.0, *(m.inicio_seg for m in marcas[1:]), fim]
    return [
        CapituloNaLive(marca.titulo, tuple(para_live(de, ate, trechos)))
        for marca, (de, ate) in zip(marcas, pairwise(bordas), strict=False)
    ]


def _inicio(item: Any, pontos: Sequence[Ponto], *, primeiro: bool, colado: bool) -> float:
    if not isinstance(item, dict):
        raise CapitulosRecusados("a resposta trouxe um capítulo sem lugar e sem título")
    if item.get("ponto") is not None:
        return _do_ponto(item["ponto"], pontos)
    escrito = str(item.get("inicio") or "").strip()
    segundos = segundos_do_tempo(escrito)
    if segundos is None:
        raise CapitulosRecusados("a resposta não disse onde um dos capítulos começa")
    if (primeiro and segundos == 0) or not pontos:
        return float(segundos)
    perto = min(pontos, key=lambda p: abs(p.inicio_seg - segundos))
    if colado and abs(perto.inicio_seg - segundos) <= _PERTO_DA_FALA_SEG:
        return perto.inicio_seg
    marcado = next((p for p in pontos if int(p.inicio_seg) == segundos), None)
    if marcado is None:
        raise CapitulosRecusados(f"{escrito} não é o começo de nenhuma fala")
    return marcado.inicio_seg


def _do_ponto(numero: Any, pontos: Sequence[Ponto]) -> float:
    if isinstance(numero, str) and numero.strip().isdecimal():
        numero = int(numero)
    ponto = next((p for p in pontos if _e_inteiro(numero) and p.numero == numero), None)
    if ponto is None:
        raise CapitulosRecusados(f"o ponto {numero} não existe na fala do corte")
    return ponto.inicio_seg


def _titulo(item: dict) -> str:
    # Uma linha só: quebra no meio do título viraria outra linha da descrição.
    titulo = " ".join(str(item.get("titulo") or "").split())
    if not titulo:
        raise CapitulosRecusados("um dos capítulos veio sem título")
    return titulo


def _e_inteiro(valor: object) -> TypeGuard[int]:
    return isinstance(valor, int) and not isinstance(valor, bool)
