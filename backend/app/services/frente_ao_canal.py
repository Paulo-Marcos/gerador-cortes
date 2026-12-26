"""A lista "Cada vídeo frente ao canal" das Análises (RN-68).

Só lê o banco: as medidas são as que o `medida_28_dias` já guardou, sem consulta nova
ao YouTube.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime, timedelta

from app.database import AsyncSessionLocal
from app.domain.compartilhado.plataforma import Plataforma
from app.domain.publicacao.frente_ao_canal import (
    TipoDeVideo,
    VideoMedido,
    comparar_retencao,
    comparar_views,
    tipo_pela_duracao,
)
from app.domain.publicacao.janela_da_medida import DIAS_DA_MEDIDA, dia_do_relatorio
from app.domain.publicacao.studio_youtube import id_do_video
from app.models import Corte, MedidaDos28Dias, PublicacaoShort, YoutubeVideoStat
from app.models.medidas import FALHOU, MEDIDO
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession


async def listar(
    tipo: TipoDeVideo, *, pular: int, limite: int, agora: datetime | None = None
) -> dict:
    """Os vídeos no ar que já completaram 28 dias, dos mais novos aos mais antigos.

    Os que ainda não completaram vão só contados: listados, tomariam as primeiras páginas
    sem ter o que comparar.
    """
    hoje = dia_do_relatorio(agora or datetime.utcnow())
    async with AsyncSessionLocal() as db:
        sabidos = await tipos_sabidos(db)
        medidas = {m.video_id: m for m in await db.scalars(select(MedidaDos28Dias))}
        stats = list(await db.scalars(select(YoutubeVideoStat)))
        ultima_sync = await db.scalar(select(func.max(YoutubeVideoStat.sincronizado_em)))

    def tipo_de(stat: YoutubeVideoStat) -> TipoDeVideo:
        return tipo_do_video(stat.video_id, stat.duracao_seg, sabidos)

    # O vídeo que saiu do ar segue na base: ele foi parte do normal daquela época.
    canal = {
        s.video_id: video_medido(medidas[s.video_id], tipo_de(s))
        for s in stats
        if s.video_id in medidas and medidas[s.video_id].estado == MEDIDO
    }
    no_ar = sorted(
        (
            (s.publicado_em, s)
            for s in stats
            if s.publico and s.publicado_em and s.sincronizado_em == ultima_sync
            if tipo_de(s) is tipo
        ),
        key=lambda par: par[0],
        reverse=True,
    )
    fechados = [(em, s) for em, s in no_ar if _fecha_em(em) < hoje]
    em_curso = [_fecha_em(em) for em, _ in no_ar[: len(no_ar) - len(fechados)]]
    linhas = [_situacao(s, em, medidas.get(s.video_id)) for em, s in fechados]
    pagina = linhas[pular : pular + limite]
    for linha in pagina:
        video = canal.get(linha["video_id"])
        if video:
            linha["views"] = comparar_views(video, canal.values())
            linha["retencao"] = comparar_retencao(video, canal.values())
    return {
        "total": len(linhas),
        "medidos": sum(linha["estado"] == "medido" for linha in linhas),
        "na_fila": sum(linha["estado"] == "na_fila" for linha in linhas),
        "em_curso": len(em_curso),
        "proximo_fecha_em": min(em_curso, default=None),
        "tipo_pela_duracao": sum(s.video_id not in sabidos for _, s in fechados),
        "videos": pagina,
    }


async def tipos_sabidos(db: AsyncSession) -> Mapping[str, TipoDeVideo]:
    """O tipo dos vídeos que o app publicou. O casamento por título fica de fora: o short
    costuma levar o mesmo título do corte."""
    cortes = await db.scalars(select(Corte.youtube_video_id).where(Corte.youtube_video_id != ""))
    shorts = await db.scalars(
        select(PublicacaoShort.url).where(
            PublicacaoShort.plataforma == Plataforma.YOUTUBE_SHORTS.value,
            PublicacaoShort.url != "",
        )
    )
    return {video_id: TipoDeVideo.CORTE for video_id in cortes if video_id} | {
        id_do_video(url): TipoDeVideo.SHORT for url in shorts
    }


def tipo_do_video(
    video_id: str, duracao_seg: float, sabidos: Mapping[str, TipoDeVideo]
) -> TipoDeVideo:
    return sabidos.get(video_id) or tipo_pela_duracao(duracao_seg)


def video_medido(medida: MedidaDos28Dias, tipo: TipoDeVideo) -> VideoMedido:
    return VideoMedido(
        tipo=tipo,
        duracao_seg=medida.duracao_seg,
        inicio=medida.inicio,
        views=medida.views_comparaveis or 0,
        retencao_pct=medida.retencao_media_pct,
    )


def _fecha_em(no_ar_em: datetime) -> date:
    return dia_do_relatorio(no_ar_em) + timedelta(days=DIAS_DA_MEDIDA - 1)


def _situacao(stat: YoutubeVideoStat, no_ar_em: datetime, medida: MedidaDos28Dias | None) -> dict:
    proxima = medida.proxima_tentativa_em if medida and medida.estado == FALHOU else None
    return {
        "video_id": stat.video_id,
        "titulo": stat.titulo,
        "duracao_seg": stat.duracao_seg,
        "publicado_em": dia_do_relatorio(no_ar_em),
        "estado": medida.estado if medida else "na_fila",
        "tenta_de_novo_em": proxima.date() if proxima else None,
        "views": None,
        "retencao": None,
    }
