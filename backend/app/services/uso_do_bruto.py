"""Quem está lendo o bruto e quem quer trocá-lo não se cruzam (RN-72 a RN-74).

O render do short lê o arquivo do bruto, a janela e a transcrição em momentos diferentes,
ao longo de minutos. Trocar o bruto no meio misturaria os dois: a janela de um com a fala
do outro, ou um arquivo apagado. Então a troca espera os renders em curso daquele corte, e
o render que chega durante a troca espera o bruto novo.

Em memória: um operador e um processo, como o `ShortsProgress`.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path

from app.domain.compartilhado.tempo_da_live import Trecho
from app.models import Corte
from app.services.capitulos_do_corte import levar_os_capitulos
from app.services.regioes_do_bruto import levar_as_regioes
from app.services.shorts_do_bruto import levar_os_shorts
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


@dataclass
class _Portao:
    lendo: int = 0
    trocando: int = 0
    # Quem lê, troca ou espera: com alguém aqui, o portão não sai do mapa.
    presentes: int = 0
    aviso: asyncio.Condition = field(default_factory=asyncio.Condition)


_portoes: dict[str, _Portao] = {}


@asynccontextmanager
async def bruto_parado(corte_id: str) -> AsyncIterator[None]:
    """O render de um short do corte: enquanto dura, o bruto não é trocado."""
    async with _no_portao(corte_id) as portao:
        async with portao.aviso:
            await portao.aviso.wait_for(lambda: not portao.trocando)
            portao.lendo += 1
        try:
            yield
        finally:
            portao.lendo -= 1


@asynccontextmanager
async def troca_do_bruto(
    db: AsyncSession, corte: Corte, bruto: Path, segmentos: Sequence[Trecho]
) -> AsyncIterator[None]:
    """A troca do bruto, do fim dos renders que o usam até o antigo ser apagado.

    Quem chama grava o bruto novo e faz o commit dentro do bloco: as regiões de layout e
    os shorts mudam de tempo na mesma transação que o arquivo.
    """
    async with _no_portao(corte.id) as portao:
        portao.trocando += 1
        try:
            if portao.lendo:
                logger.info("[Bruto] corte=%s pronto, à espera do render de um short", corte.id[:8])
            async with portao.aviso:
                await portao.aviso.wait_for(lambda: not portao.lendo)
            await levar_as_regioes(db, corte, bruto, segmentos)
            await levar_os_shorts(db, corte)
            await levar_os_capitulos(db, corte)
            yield
        finally:
            portao.trocando -= 1


@asynccontextmanager
async def _no_portao(corte_id: str) -> AsyncIterator[_Portao]:
    portao = _portoes.setdefault(corte_id, _Portao())
    portao.presentes += 1
    try:
        yield portao
    finally:
        portao.presentes -= 1
        if not portao.presentes:
            _portoes.pop(corte_id, None)
        async with portao.aviso:
            portao.aviso.notify_all()
