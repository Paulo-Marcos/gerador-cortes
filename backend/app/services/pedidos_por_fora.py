"""O que o operador pediu de IA por fora da cadeia automática (RN-61) e ainda roda.

O banco não conta: a contagem de trechos e a baixa da IA só são gravadas no fim, minutos
depois do pedido. Sem saber disto, a cadeia chamaria a mesma IA para o mesmo trabalho. Só
memória, como a própria chamada: se o backend cai, as duas somem juntas.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Coroutine, Iterator
from contextlib import AbstractContextManager, contextmanager
from functools import wraps
from typing import Any, Concatenate, ParamSpec, TypeVar

P = ParamSpec("P")
T = TypeVar("T")

# Um aviso de fim por pedido em curso: as análises por live, os trechos por corte.
_EmCurso = dict[str, list[asyncio.Event]]
_analises: _EmCurso = {}
_trechos: _EmCurso = {}


@contextmanager
def _marcado(em_curso: _EmCurso, chave: str) -> Iterator[None]:
    fim = asyncio.Event()
    em_curso.setdefault(chave, []).append(fim)
    try:
        yield
    finally:
        fim.set()
        em_curso[chave].remove(fim)
        if not em_curso[chave]:
            del em_curso[chave]


async def _esperar(em_curso: _EmCurso, chave: str) -> bool:
    """Volta quando os pedidos de agora terminarem; diz se havia algum."""
    avisos = list(em_curso.get(chave, ()))
    for fim in avisos:
        await fim.wait()
    return bool(avisos)


def analisando(projeto_id: str) -> AbstractContextManager[None]:
    """O status da live não basta: os cortes e o `analisado` são gravados antes do fim."""
    return _marcado(_analises, projeto_id)


def como_analise(
    funcao: Callable[Concatenate[str, P], Awaitable[T]],
) -> Callable[Concatenate[str, P], Coroutine[Any, Any, T]]:
    """Decora a análise de uma live, cujo primeiro argumento é o `projeto_id`."""

    @wraps(funcao)
    async def contada(projeto_id: str, /, *args: P.args, **kwargs: P.kwargs) -> T:
        with analisando(projeto_id):
            return await funcao(projeto_id, *args, **kwargs)

    return contada


def ha_analise(projeto_id: str) -> bool:
    return projeto_id in _analises


async def esperar_as_analises(projeto_id: str) -> bool:
    return await _esperar(_analises, projeto_id)


def gerando_trechos(corte_id: str) -> AbstractContextManager[None]:
    return _marcado(_trechos, corte_id)


async def esperar_os_trechos_do_corte(corte_id: str) -> bool:
    return await _esperar(_trechos, corte_id)
