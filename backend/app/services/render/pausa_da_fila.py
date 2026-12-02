"""Pausar a fila de render pela gaveta (D-1145, DIRECAO §7.11). RN-44.

Onde a pausa mora: no portão das vagas de render (`vaga_de_render`), que corte e
short dividem (D-843), e não na pasta do worker. Um render de corte são vários
pedidos ao worker (grade, cada fatia de overlay, o encode final); segurar o
arquivo `req_` no meio deles pararia o corte pela metade, com a vaga ocupada.
No portão, a pausa segura só quem ainda não começou: o render que já ocupa a
vaga termina, e o próximo espera o "Retomar".

Por que na memória, e não no banco: o estado vive o mesmo tanto que a fila que
ele segura. A fila (`RenderProgressStore`, as vagas, as tasks) some quando o
backend reinicia; uma pausa que sobrevivesse seguraria o PRIMEIRO render do dia
seguinte sem ninguém lembrar de ter pausado. Recarregar a página não a perde: a
gaveta lê o estado do backend, não da aba.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable

ETAPA_DA_PAUSA = "Fila pausada: começa quando você retomar"

# Quanto o render que espera demora para notar o "Retomar". Um segundo não pesa
# diante de um render de minutos, e dispensa amarrar um Event a um event loop.
INTERVALO_DA_ESPERA_SEG = 1.0

_pausada = False


def fila_pausada() -> bool:
    return _pausada


def pausar_fila() -> bool:
    """Daqui em diante nenhum render novo começa; devolve o estado novo."""
    global _pausada
    _pausada = True
    return _pausada


def retomar_fila() -> bool:
    """Solta quem esperava a vez; devolve o estado novo."""
    global _pausada
    _pausada = False
    return _pausada


async def aguardar_fila_retomada(avisar: Callable[[str], None]) -> None:
    """Segura quem vai começar enquanto a fila estiver pausada, com o motivo na tela."""
    if not _pausada:
        return
    avisar(ETAPA_DA_PAUSA)
    while _pausada:
        await asyncio.sleep(INTERVALO_DA_ESPERA_SEG)
