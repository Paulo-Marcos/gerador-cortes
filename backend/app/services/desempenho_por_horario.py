"""O desempenho do canal por dia e hora, a partir das medidas já guardadas (RN-86).

Só o YouTube tem o que ler: das outras redes o app ainda não busca desempenho.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, tzinfo

from app.database import AsyncSessionLocal
from app.domain.compartilhado.plataforma import Plataforma
from app.domain.publicacao.desempenho_por_horario import (
    DesempenhoPorHorario,
    VideoNoHorario,
    ler_desempenho,
)
from app.domain.publicacao.frente_ao_canal import TipoDeVideo
from app.domain.publicacao.studio_youtube import id_do_video
from app.models import Corte, MedidaDos28Dias, PublicacaoShort, YoutubeVideoStat
from app.models.medidas import MEDIDO
from app.services.frente_ao_canal import tipo_do_video, tipos_sabidos, video_medido
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True)
class LeituraDoCanal:
    """`hora_incerta` = vídeos medidos que ficaram fora por não se saber quando foram ao ar."""

    desempenho: DesempenhoPorHorario
    hora_incerta: int


async def ler(tipo: TipoDeVideo, *, fuso: tzinfo | None = None) -> LeituraDoCanal:
    """`fuso` nulo = o do computador, o mesmo em que o operador escolhe os horários."""
    async with AsyncSessionLocal() as db:
        sabidos = await tipos_sabidos(db)
        incertos = await _de_hora_incerta(db)
        linhas = await db.execute(
            select(YoutubeVideoStat, MedidaDos28Dias)
            .join(MedidaDos28Dias, MedidaDos28Dias.video_id == YoutubeVideoStat.video_id)
            .where(MedidaDos28Dias.estado == MEDIDO, YoutubeVideoStat.publicado_em.is_not(None))
        )
        medidos = [
            (stat.video_id, stat.publicado_em, video_medido(medida, tipo))
            for stat, medida in linhas
            if tipo_do_video(stat.video_id, stat.duracao_seg, sabidos) is tipo
        ]
    no_horario = [
        VideoNoHorario(video, no_ar_em.replace(tzinfo=UTC).astimezone(fuso))
        for video_id, no_ar_em, video in medidos
        if video_id not in incertos
    ]
    # Fora do laço: a base de cada vídeo relê o canal inteiro.
    desempenho = await asyncio.to_thread(ler_desempenho, no_horario, [v for _, _, v in medidos])
    return LeituraDoCanal(desempenho, hora_incerta=len(medidos) - len(no_horario))


async def _de_hora_incerta(db: AsyncSession) -> set[str]:
    """Os que o app enviou sem agendar: sobem não listados e viram públicos à mão, e a data
    do YouTube pode ser a do envio."""
    cortes = await db.scalars(
        select(Corte.youtube_video_id).where(
            Corte.youtube_video_id != "", Corte.youtube_scheduled_at == ""
        )
    )
    shorts = await db.scalars(
        select(PublicacaoShort.url).where(
            PublicacaoShort.plataforma == Plataforma.YOUTUBE_SHORTS.value,
            PublicacaoShort.url != "",
            PublicacaoShort.agendado_para.is_(None),
        )
    )
    return set(cortes) | {id_do_video(url) for url in shorts}
