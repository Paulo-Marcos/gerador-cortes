"""RN-54: a publicação que ficou pela metade envelhece, e a velha sai da fila (#579).

O item do lote que parou antes de "publicado" fica gravado para sempre. Sem um
prazo, a fila acumula dezenas de linhas que ninguém mais vai publicar, e a
pendência de ontem se perde no meio delas.

Vencer é uma CONTA sobre as datas, e não um estado gravado por uma rotina: nada
muda no registro, no post já agendado na rede ou na aba que o robô vigia. O que a
data decide é só onde a tela mostra a pendência, e a retomada recomeça a conta.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from app.domain.publicacao.ritmo_publicacao import ESTADOS_TERMINAIS, EstadoItem

PRAZO_EM_DIAS = 14

# Tudo o que ainda pede um gesto. `AGUARDANDO` e `PREPARANDO` entram porque a raia
# vive na memória: se o backend reinicia, ninguém mais vai subir aquele item.
ESTADOS_PENDENTES: frozenset[EstadoItem] = frozenset(EstadoItem) - ESTADOS_TERMINAIS


class SituacaoDaPendencia(StrEnum):
    VIVA = "viva"
    VENCIDA = "vencida"
    DISPENSADA = "dispensada"


def idade_em_dias(desde: datetime, agora: datetime) -> int:
    """Dias completos desde o instante; o que ainda não chegou tem idade zero.

    >>> idade_em_dias(datetime(2026, 12, 1, 18), datetime(2026, 12, 3, 17))
    1
    >>> idade_em_dias(datetime(2026, 12, 9), datetime(2026, 12, 3))
    0
    """
    return max(0, (agora - desde).days)


def situacao_da_pendencia(
    *,
    criado_em: datetime,
    agora: datetime,
    agendado_para: datetime | None = None,
    retomada_em: datetime | None = None,
    dispensada_em: datetime | None = None,
    interrompida: bool = False,
) -> SituacaoDaPendencia:
    """Onde a pendência aparece: na fila, ou fora dela por prazo ou por escolha (RN-54).

    O prazo conta do instante mais tarde entre a entrada no lote, a data marcada e a
    retomada: um item agendado para o mês que vem não venceu, por mais velho que seja.
    O envio por API que parou no meio não vence (RN-67): ele impede repetir o vídeo, e
    fora da fila o operador não veria por quê.

    >>> from datetime import timedelta
    >>> entrou = datetime(2026, 12, 1, 10)
    >>> situacao_da_pendencia(criado_em=entrou, agora=entrou + timedelta(days=14)).value
    'viva'
    >>> situacao_da_pendencia(criado_em=entrou, agora=entrou + timedelta(days=15)).value
    'vencida'
    """
    if dispensada_em is not None:
        return SituacaoDaPendencia.DISPENSADA
    referencia = max(m for m in (criado_em, agendado_para, retomada_em) if m is not None)
    if not interrompida and idade_em_dias(referencia, agora) > PRAZO_EM_DIAS:
        return SituacaoDaPendencia.VENCIDA
    return SituacaoDaPendencia.VIVA
