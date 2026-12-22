"""Marcos da esteira que não são mudança de status (D-1329).

O render e o envio ao YouTube não mudam o corte ao começar, e o que falha ou é
cancelado não muda nada: sem estes marcos não se sabe quanto duraram. As
mudanças de status se anotam sozinhas (`models/linha_do_tempo.py`).
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import AsyncIterator, Awaitable
from contextlib import asynccontextmanager

from app.database import AsyncSessionLocal
from app.models.linha_do_tempo import MarcoDaEsteira
from app.services.tasks import fire_and_forget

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


async def _gravar_ate_o_fim(entidade: str, entidade_id: str, marco: str) -> None:
    """Grava o marco mesmo se quem espera for cancelado; o cancelamento segue seu curso."""
    await asyncio.shield(fire_and_forget(registrar_marco(entidade, entidade_id, marco)))


async def _registrar_desfecho(entidade: str, entidade_id: str, marco: str) -> None:
    """Grava o desfecho sem deixar um "Parar" tardio trocá-lo.

    O trabalho já acabou quando este marco é gravado: se o cancelamento chegasse a
    quem espera, um vídeo pronto apareceria como "Render final cancelado". Só serve a
    um trabalho único: num lote, engolir o cancelamento começaria o próximo item.
    """
    try:
        await _gravar_ate_o_fim(entidade, entidade_id, marco)
    except asyncio.CancelledError:
        tarefa = asyncio.current_task()
        if tarefa is not None:
            tarefa.uncancel()


@asynccontextmanager
async def cronometrando(entidade: str, entidade_id: str, etapa: str) -> AsyncIterator[None]:
    """`<etapa>_iniciado` ao entrar; `_concluido`, `_falhou` ou `_cancelado` ao sair."""
    await registrar_marco(entidade, entidade_id, f"{etapa}_iniciado")
    try:
        yield
    except asyncio.CancelledError:
        await _registrar_desfecho(entidade, entidade_id, f"{etapa}_cancelado")
        raise
    except Exception:
        await _registrar_desfecho(entidade, entidade_id, f"{etapa}_falhou")
        raise
    await _registrar_desfecho(entidade, entidade_id, f"{etapa}_concluido")


async def cronometrar_envio_ao_youtube(corte_id: str, envio: Awaitable[dict]) -> dict:
    """Marca início e desfecho do envio, que devolve o erro em vez de levantá-lo."""
    await registrar_marco("corte", corte_id, "envio_youtube_iniciado")
    desfecho = "falhou"
    try:
        resultado = await envio
        if resultado.get("status") == "ok":
            desfecho = "concluido"
        return resultado
    except asyncio.CancelledError:
        desfecho = "cancelado"
        raise
    finally:
        await _gravar_ate_o_fim("corte", corte_id, f"envio_youtube_{desfecho}")
