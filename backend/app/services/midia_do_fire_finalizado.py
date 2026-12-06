"""Finalizar o Fire de uma live já limpa solta a mídia que ele guardava (D-1278).

O Limpar da live poupa a mídia do Fire com shorts pendentes (RN-15) e marca a
live como limpa mesmo assim: o que ficou é de propósito. Mas a pendência tem
fim, quando o operador marca os shorts como finalizados, e nada soltava o que o
Fire guardava. Na PROD, em 06/12/2026, cinco lives "limpas" ainda ocupavam
16,6 GB de bruto e camadas de short, e a Biblioteca (D-1271) já não as mostrava.

O Limpar já foi pedido; o Fire só o adiou. Por isso a mídia sai sem outro
clique, pela mesma regra do Limpar de um corte (`limpar_corte`). Live ainda não
limpa fica como está: limpar é decisão do Limpar. O que não sair (arquivo em
uso no Windows) devolve a live à lista de limpar, como o Limpar faria.

Ordem da ADR-0016: lê numa sessão curta, apaga numa thread (são GB, D-645) e
grava numa segunda sessão. Recebe a fábrica de sessões de quem chama, porque
precisa de duas transações em volta do disco.
"""

from __future__ import annotations

import asyncio
import logging

from app.models import Corte, Projeto
from app.services.media_retention import MediaRetentionService, RetentionReport
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

logger = logging.getLogger(__name__)


async def soltar_se_a_live_ja_foi_limpa(
    corte_id: str, sessoes: async_sessionmaker[AsyncSession]
) -> RetentionReport | None:
    """Solta a mídia do Fire finalizado numa live já limpa; `None` se não há o que soltar."""
    async with sessoes() as db:
        corte = await db.get(Corte, corte_id)
        projeto = await db.get(Projeto, corte.projeto_id) if corte else None
    if not (corte and projeto and projeto.arquivos_limpos and corte.shorts_finalizados_em):
        return None

    bruto, sinal = corte.arquivo_clip_path, corte.is_pos_producao
    relatorio = await asyncio.to_thread(MediaRetentionService.limpar_corte, corte)
    async with sessoes() as db, db.begin():
        await _gravar_o_que_saiu(db, corte, bruto=bruto, sinal=sinal)
        if relatorio.pulados or relatorio.erros:
            await _devolver_a_live_para_limpar(db, corte.projeto_id)
    logger.info(
        "[Limpeza] Fire finalizado corte=%s: %s MB liberados, %d resto(s), %d erro(s)",
        corte_id[:8],
        relatorio.liberado_mb,
        len(relatorio.pulados),
        len(relatorio.erros),
    )
    return relatorio


async def _gravar_o_que_saiu(db: AsyncSession, solto: Corte, *, bruto: str, sinal: int) -> None:
    """Esquece o bruto que saiu (se ninguém gravou outro no meio) e o vídeo final que saiu."""
    corte = await db.get(Corte, solto.id)
    if corte is None:
        return
    if bruto and not solto.arquivo_clip_path and corte.arquivo_clip_path == bruto:
        corte.arquivo_clip_path = ""
    if sinal and not solto.is_pos_producao:
        corte.is_pos_producao = 0


async def _devolver_a_live_para_limpar(db: AsyncSession, projeto_id: str) -> None:
    projeto = await db.get(Projeto, projeto_id)
    if projeto is not None:
        projeto.arquivos_limpos = False
