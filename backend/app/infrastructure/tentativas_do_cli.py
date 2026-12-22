"""A vez na fila do CLI e as novas tentativas, iguais no Claude e no Gemini (#578)."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import TypeVar

from app.infrastructure.causa_da_falha import ErroDoCli
from app.infrastructure.disjuntor_ia import Chamada, IaSuspensa

logger = logging.getLogger(__name__)

T = TypeVar("T")
Vaga = Callable[[], AbstractAsyncContextManager[object]]


@asynccontextmanager
async def _na_vez(vaga: Vaga, chamada: Chamada) -> AsyncIterator[None]:
    """Ocupa a vaga com o provider liberado: o disjuntor pode abrir durante a espera.

    Quem descobre a suspensão já com a vaga a devolve antes de esperar o "Retomar".
    """
    while True:
        await chamada.passar()
        async with vaga():
            if chamada.suspensa:
                continue
            yield
            return


async def tentar_ate_conseguir(
    executar: Callable[[], Awaitable[T]],
    *,
    vaga: Vaga,
    chamada: Chamada,
    tentativas: int,
    espera: Callable[[int], float],
) -> T:
    """Roda `executar` na vez da chamada, repetindo só o erro transitório."""
    tentativas = max(1, tentativas)
    ultimo: ErroDoCli | None = None
    for tentativa in range(tentativas):
        try:
            async with _na_vez(vaga, chamada):
                try:
                    return await executar()
                except Exception as exc:
                    # Ainda com a vaga: contada depois, a próxima da fila já teria saído.
                    chamada.falhou(exc)
                    raise
        except IaSuspensa:
            # Suspensa entre duas tentativas: a falha desta chamada é a que ela teve.
            if ultimo is not None:
                raise ultimo from None
            raise
        except ErroDoCli as exc:
            if not exc.transient or tentativa == tentativas - 1:
                raise
            ultimo = exc
            pausa = espera(tentativa)
            logger.warning(
                "[IA] erro transitório (tentativa %d/%d): %s — nova tentativa em %.0fs",
                tentativa + 1,
                tentativas,
                exc,
                pausa,
            )
            await asyncio.sleep(pausa)
    raise AssertionError("inalcançável: o laço sempre devolve ou levanta")  # pragma: no cover
