"""A medida da webcam que fica com a passagem quando a live sai do app (RN-56, RN-69)."""

from __future__ import annotations

import json
from collections.abc import Collection
from dataclasses import replace

from app.domain.passagem.montagem import ItemDaMontagem, itens_do_json, itens_para_json
from app.domain.passagem.video_montado import VideoMontado
from app.domain.projeto.trecho_da_live import recortar_medida
from app.models import Montagem, PassagemGuardada, Projeto, StatusProjeto
from app.services.sincronia_da_live import VERSAO
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession


async def levar_da_live(db: AsyncSession, video_ids: Collection[str], medida: str | None) -> None:
    """Copia o trecho da medida para cada passagem da live, onde quer que ela esteja.

    Só na remoção: até lá, quem responde é a live, que pode ser medida de novo. Quem chama
    confirma a transação.
    """
    da_live = json.loads(medida) if medida else {}
    if da_live.get("versao") != VERSAO:
        return

    def com_a_medida(itens: list[ItemDaMontagem]) -> list[ItemDaMontagem]:
        return [
            replace(i, sincronia=recortar_medida(da_live, i.inicio_seg, i.fim_seg) or i.sincronia)
            if i.video_id in video_ids
            else i
            for i in itens
        ]

    guardadas = await db.scalars(
        select(PassagemGuardada).where(PassagemGuardada.video_id.in_(video_ids))
    )
    for passagem in guardadas:
        trecho = recortar_medida(da_live, passagem.inicio_seg, passagem.fim_seg)
        if trecho is not None:
            passagem.sincronia = json.dumps(trecho)
    for id_, texto in (await db.execute(select(Montagem.id, Montagem.itens))).all():
        antes = itens_do_json(texto)
        depois = com_a_medida(antes)
        if depois == antes:
            continue
        # A data fica: ela diz quando o operador mexeu, e aqui não foi ele.
        await db.execute(
            update(Montagem)
            .where(Montagem.id == id_)
            .values(
                itens=itens_para_json(depois),
                atualizado_em=Montagem.atualizado_em,
            )
        )
    # O vídeo que falhou e ainda vai ser reiniciado.
    inacabados = select(Projeto).where(
        Projeto.montagem.is_not(None), Projeto.status != StatusProjeto.PRONTO
    )
    for projeto in await db.scalars(inacabados):
        montado = VideoMontado.do_json(projeto.montagem or "")
        projeto.montagem = replace(montado, itens=com_a_medida(montado.itens)).para_json()
