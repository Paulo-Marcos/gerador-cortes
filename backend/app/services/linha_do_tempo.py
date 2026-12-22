"""Marcos da esteira que não são mudança de status (D-1329).

O render não muda o status do corte ao começar, e um render que falha ou é
cancelado não muda nada: sem estes marcos não se sabe quanto ele durou nem
quanto esperou pela vaga. As mudanças de status se anotam sozinhas
(`models/linha_do_tempo.py`).
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from app.database import AsyncSessionLocal
from app.models.linha_do_tempo import MarcoDaEsteira

logger = logging.getLogger(__name__)


async def registrar_marco(entidade: str, entidade_id: str, marco: str) -> None:
    """Grava um marco; uma falha aqui vira aviso, nunca derruba o trabalho medido."""
    try:
        async with AsyncSessionLocal() as db, db.begin():
            db.add(
                MarcoDaEsteira(
                    id=str(uuid.uuid4()), entidade=entidade, entidade_id=entidade_id, marco=marco
                )
            )
    except Exception:  # noqa: BLE001 — marco perdido vira aviso, não derruba o render
        # O driver pode trocar um cancelamento que chega no meio da gravação por
        # um erro comum; engoli-lo faria o render ignorar o "Parar" do operador.
        tarefa = asyncio.current_task()
        if tarefa is not None and tarefa.cancelling():
            raise asyncio.CancelledError from None
        logger.warning("[linha do tempo] marco %s de %s não gravado", marco, entidade_id)


@asynccontextmanager
async def cronometrando(entidade: str, entidade_id: str, etapa: str) -> AsyncIterator[None]:
    """`<etapa>_iniciado` ao entrar; `_concluido`, `_falhou` ou `_cancelado` ao sair."""
    await registrar_marco(entidade, entidade_id, f"{etapa}_iniciado")
    try:
        yield
    except asyncio.CancelledError:
        await registrar_marco(entidade, entidade_id, f"{etapa}_cancelado")
        raise
    except Exception:
        await registrar_marco(entidade, entidade_id, f"{etapa}_falhou")
        raise
    await registrar_marco(entidade, entidade_id, f"{etapa}_concluido")
