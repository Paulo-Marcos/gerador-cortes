"""O desempenho do canal por dia e hora, a partir das medidas já guardadas (RN-86).

Do YouTube vem a medida de 28 dias (RN-65); do Instagram, as views de cada Reel aos 7 dias
(RN-87). Cada rede só se compara com ela mesma. O TikTok o app ainda não lê.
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
from app.domain.publicacao.frente_ao_canal import TipoDeVideo, VideoMedido
from app.domain.publicacao.janela_da_medida import DIAS_DA_MEDIDA
from app.domain.publicacao.medida_do_reel import IDADE_DA_MEDIDA
from app.domain.publicacao.studio_youtube import id_do_video
from app.models import Corte, MedidaDos28Dias, PublicacaoShort, YoutubeVideoStat
from app.models.medidas import MEDIDO
from app.services import desempenho_dos_reels
from app.services.desempenho_dos_reels import ReelMedido
from app.services.frente_ao_canal import tipo_do_video, tipos_sabidos, video_medido
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True)
class LeituraDoCanal:
    """`hora_incerta` = vídeos medidos que ficaram fora por não se saber quando foram ao ar.

    `dias_da_medida` = em quantos dias de vida as views foram contadas.
    """

    desempenho: DesempenhoPorHorario
    hora_incerta: int
    dias_da_medida: int


async def ler(tipo: TipoDeVideo, *, fuso: tzinfo | None = None) -> LeituraDoCanal:
    """`fuso` nulo = o do computador, o mesmo em que o operador escolhe os horários."""
    async with AsyncSessionLocal() as db:
        sabidos = await tipos_sabidos(db)
        incertos = await _de_hora_incerta(db)
        linhas = await db.execute(
            select(YoutubeVideoStat, MedidaDos28Dias)
            .join(MedidaDos28Dias, MedidaDos28Dias.video_id == YoutubeVideoStat.video_id)
            .where(MedidaDos28Dias.estado == MEDIDO)
        )
        medidos = [
            (stat.video_id, stat.publicado_em, video_medido(medida, tipo))
            for stat, medida in linhas
            if stat.publicado_em and tipo_do_video(stat.video_id, stat.duracao_seg, sabidos) is tipo
        ]
    no_horario = [
        VideoNoHorario(video, no_ar_em.replace(tzinfo=UTC).astimezone(fuso))
        for video_id, no_ar_em, video in medidos
        if video_id not in incertos
    ]
    # Fora do laço: a base de cada vídeo relê o canal inteiro.
    desempenho = await asyncio.to_thread(ler_desempenho, no_horario, [v for _, _, v in medidos])
    return LeituraDoCanal(
        desempenho,
        hora_incerta=len(medidos) - len(no_horario),
        dias_da_medida=DIAS_DA_MEDIDA,
    )


async def ler_reels(*, fuso: tzinfo | None = None) -> LeituraDoCanal:
    """A mesma conta para o Instagram, que informa a hora real de todo Reel."""
    no_horario = [_reel_no_horario(r, fuso) for r in await desempenho_dos_reels.medir_reels()]
    desempenho = await asyncio.to_thread(ler_desempenho, no_horario, [v.medido for v in no_horario])
    return LeituraDoCanal(desempenho, hora_incerta=0, dias_da_medida=IDADE_DA_MEDIDA.days)


def _reel_no_horario(reel: ReelMedido, fuso: tzinfo | None) -> VideoNoHorario:
    no_ar_em = reel.publicado_em.replace(tzinfo=UTC).astimezone(fuso)
    # A conta de horários só usa o dia e as views; a Meta não diz a duração.
    medido = VideoMedido(
        TipoDeVideo.SHORT, 0.0, reel.publicado_em.date(), reel.views, retencao_pct=None
    )
    return VideoNoHorario(medido, no_ar_em)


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
