"""O roteiro de um vídeo feito das passagens de um tema: quais, em que ordem e por quê (RN-66).

Cada item é uma CÓPIA da passagem. O operador pode tirá-la do tema depois, e o vídeo que
ele está montando não pode perder um pedaço por isso.
"""

from __future__ import annotations

import json
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from enum import StrEnum
from typing import Any

from app.domain.compartilhado.erros import PedidoInvalido

TAMANHO_DA_PERGUNTA = 300


class PapelDaPassagem(StrEnum):
    """O que a passagem faz na história do vídeo."""

    ABERTURA = "abertura"
    CONTEXTO = "contexto"
    DESENVOLVIMENTO = "desenvolvimento"
    CONTRAPONTO = "contraponto"
    CONCLUSAO = "conclusao"


@dataclass(frozen=True)
class ItemDaMontagem:
    """Uma passagem no vídeo, com tudo o que ele precisa dela."""

    passagem_id: str
    video_id: str
    url_da_live: str
    titulo_da_live: str
    data_da_live: str
    # Em segundos da live.
    inicio_seg: float
    fim_seg: float
    fala: str
    # A pergunta que ESTA passagem responde; anda com ela quando a ordem muda.
    pergunta: str = ""
    papel: PapelDaPassagem | None = None
    # O atraso da webcam neste pedaço (`domain/projeto/trecho_da_live`), copiado quando a live
    # é removida. Nulo: a live ainda responde por ele, ou nunca foi medida (RN-69).
    sincronia: dict[str, Any] | None = None

    @property
    def pedaco(self) -> tuple[str, float, float]:
        return self.video_id, self.inicio_seg, self.fim_seg


@dataclass(frozen=True)
class Escolha:
    """O que o operador decide sobre uma passagem do vídeo."""

    passagem_id: str
    pergunta: str = ""
    papel: PapelDaPassagem | None = None


def montar_itens(
    escolhas: Iterable[Escolha], copias: Mapping[str, ItemDaMontagem]
) -> list[ItemDaMontagem]:
    """Os itens na ordem das escolhas, ou `PedidoInvalido` com o que corrigir.

    `copias` traz, por id, as passagens do tema e as que já estão na montagem.
    """
    itens: list[ItemDaMontagem] = []
    usados: set[tuple[str, float, float]] = set()
    for escolha in escolhas:
        copia = copias.get(escolha.passagem_id)
        if copia is None:
            raise PedidoInvalido("Uma das passagens já não está guardada neste tema.")
        if copia.pedaco in usados:
            raise PedidoInvalido("A mesma passagem está duas vezes na montagem.")
        pergunta = " ".join(escolha.pergunta.split())
        if len(pergunta) > TAMANHO_DA_PERGUNTA:
            raise PedidoInvalido(f"A pergunta tem no máximo {TAMANHO_DA_PERGUNTA} caracteres.")
        usados.add(copia.pedaco)
        itens.append(replace(copia, pergunta=pergunta, papel=escolha.papel))
    return itens


def com_titulo_da_live(
    itens: Iterable[ItemDaMontagem], video_ids: Collection[str], titulo: str
) -> list[ItemDaMontagem]:
    """Os itens, com o título nos que são dessas lives e ainda não o tinham."""
    return [
        replace(i, titulo_da_live=titulo) if i.video_id in video_ids and not i.titulo_da_live else i
        for i in itens
    ]


def itens_para_json(itens: Sequence[ItemDaMontagem]) -> str:
    return json.dumps([asdict(item) for item in itens], ensure_ascii=False)


def itens_do_json(texto: str) -> list[ItemDaMontagem]:
    return [
        ItemDaMontagem(**{**campos, "papel": campos["papel"] and PapelDaPassagem(campos["papel"])})
        for campos in json.loads(texto)
    ]
