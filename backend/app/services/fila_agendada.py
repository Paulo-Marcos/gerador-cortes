"""Todos os horários já ocupados de cada rede, não só o último (RN-84).

O `registro_do_lote` responde "a partir de quando" (o último agendado, RN-29); a
fila grande precisa saber o que está ocupado em cada dia, para achar as vagas do
meio. Só leitura.
"""

from __future__ import annotations

from collections.abc import Collection
from datetime import UTC, datetime

from app.domain.publicacao.agendamento import instante_do_youtube
from app.domain.publicacao.ritmo_publicacao import EstadoItem
from app.models import Corte, PublicacaoShort, YoutubeVideoStat
from app.services import registro_do_lote
from sqlalchemy import select


async def horarios_marcados(
    plataforma: str, desde: datetime, *, refeitos: Collection[str] = ()
) -> list[datetime]:
    """Quando cada item desta plataforma vai (ou foi) ao ar, de `desde` em diante.

    A data marcada vale mais que a da publicação: no agendado, `publicado_em` é a
    hora em que o robô terminou. O publicado ocupa a data dele, e o republicado as
    duas: os posts existem. O que ainda não saiu ocupa uma vaga por vídeo, a do
    pedido mais novo, e nenhuma se o operador o dispensou (RN-54), se o vídeo saiu
    depois ou se está em `refeitos`, os que vão receber data nova agora.
    """
    async with registro_do_lote.AsyncSessionLocal() as db:
        linhas = (
            await db.execute(
                select(
                    PublicacaoShort.alvo_id,
                    PublicacaoShort.estado,
                    PublicacaoShort.agendado_para,
                    PublicacaoShort.publicado_em,
                    PublicacaoShort.dispensada_em,
                    PublicacaoShort.criado_em,
                )
                .where(
                    PublicacaoShort.plataforma == plataforma,
                    PublicacaoShort.estado.not_in(registro_do_lote.ESTADOS_SEM_VAGA),
                )
                .order_by(PublicacaoShort.criado_em)
            )
        ).all()
    publicados: set[tuple[str, datetime | None]] = set()
    saiu_em: dict[str, datetime] = {}
    pendentes: dict[str, tuple[datetime, datetime | None]] = {}
    for alvo, estado, agendado, publicado, dispensada, criado in linhas:
        if estado == EstadoItem.PUBLICADO.value:
            publicados.add((alvo, agendado or publicado))
            # Compara quando SAIU, e não a ordem dos lotes: o antigo pode terminar depois.
            saiu_em[alvo] = max(publicado or criado, saiu_em.get(alvo, datetime.min))
        else:
            pendentes[alvo] = (criado, None if dispensada or alvo in refeitos else agendado)
    vagas = [quando for _, quando in publicados]
    vagas += [
        agendado
        for alvo, (criado, agendado) in pendentes.items()
        if saiu_em.get(alvo, datetime.min) < criado
    ]
    return _de_utc([quando for quando in vagas if quando], desde)


async def horarios_no_youtube(desde: datetime) -> list[datetime]:
    """O mesmo para o YouTube longo: o corte agendado, e o que saiu na hora."""
    async with registro_do_lote.AsyncSessionLocal() as db:
        agendados = (
            await db.execute(
                select(Corte.id, Corte.youtube_scheduled_at).where(Corte.youtube_scheduled_at != "")
            )
        ).all()
        publicados = (
            await db.execute(
                select(YoutubeVideoStat.corte_id, YoutubeVideoStat.publicado_em).where(
                    YoutubeVideoStat.corte_id.is_not(None),
                    YoutubeVideoStat.publicado_em.is_not(None),
                )
            )
        ).all()
    # O agendado aparece também na sincronização do canal: conta uma vez.
    por_corte = {corte: quando for corte, quando in publicados if quando}
    por_corte |= {c: lido for c, texto in agendados if (lido := instante_do_youtube(texto))}
    return _de_utc(list(por_corte.values()), desde)


def _de_utc(instantes: list[datetime], desde: datetime) -> list[datetime]:
    """No fuso local, em ordem; o banco guarda UTC sem fuso."""
    cientes = [m if m.tzinfo else m.replace(tzinfo=UTC) for m in instantes]
    return sorted(m.astimezone() for m in cientes if m >= desde)
