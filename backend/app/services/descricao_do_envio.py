"""A descrição que sobe ao YouTube com o `video.mp4` (RN-74).

Os capítulos vão no tempo do arquivo que sobe, conferidos pela duração medida dele. Sem essa
garantia a descrição vai sem a lista: capítulo no lugar errado é pior que nenhum. O texto
gravado não muda.
"""

from __future__ import annotations

import asyncio

from app.core.logging import operational_error, operational_info
from app.database import AsyncSessionLocal
from app.domain.corte.capitulos import capitulos_da_descricao, sem_capitulos
from app.models import Corte, MetadadoCorte
from app.services import refazer_capitulos, validacao_publicacao
from app.services.capitulos_do_final import avisos_do_envio, descricao_do_final
from sqlalchemy import select


async def para_subir(meta: MetadadoCorte, corte: Corte) -> tuple[MetadadoCorte, str]:
    """A descrição que sobe, e o metadado de que ela saiu: o título e as tags são os dele."""
    medida = await validacao_publicacao.medir_o_final(corte)
    final = await asyncio.to_thread(descricao_do_final, meta, corte, medida)
    if final.conserta:
        meta = await _consertada(meta)
        # A IA demora: um render que terminou nesse meio tempo é outro arquivo.
        medida = await validacao_publicacao.medir_o_final(corte)
        final = await asyncio.to_thread(descricao_do_final, meta, corte, medida)
    if final.sobe_sem_eles:
        operational_info("YouTube", "Descrição sem capítulos: não dá para garantir o tempo deles")
    return meta, final.para_subir


def do_arquivo(texto: str) -> str:
    """A do `metadados.txt`, para o corte sem metadado no banco: o tempo dela não tem registro."""
    return sem_capitulos(texto.strip())


async def avisos(meta: MetadadoCorte | None, corte: Corte) -> list[str]:
    """O que a tela diz antes de publicar, com o mesmo arquivo que vai subir."""
    if meta is None:
        return []
    # A tela pede isto de todos os cortes: sem capítulo, não vale abrir o arquivo.
    tem_lista = capitulos_da_descricao(meta.descricao_youtube or "")
    medida = await validacao_publicacao.medir_o_final(corte) if tem_lista else None
    return await asyncio.to_thread(avisos_do_envio, meta, corte, medida)


async def _consertada(meta: MetadadoCorte) -> MetadadoCorte:
    """Quem publica sem abrir o corte também ganha o conserto; sem ele, a lista só não sobe."""
    try:
        await refazer_capitulos.consertar(meta.corte_id)
    except Exception as erro:  # noqa: BLE001 — IA fora do ar não impede a publicação
        operational_error("YouTube", f"Capítulos sem conserto antes do envio: {erro}")
    async with AsyncSessionLocal() as db:
        consulta = select(MetadadoCorte).where(MetadadoCorte.corte_id == meta.corte_id)
        return (await db.scalars(consulta)).one()
