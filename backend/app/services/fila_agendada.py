"""Todos os horários já ocupados de cada rede, não só o último (RN-84).

O `registro_do_lote` responde "a partir de quando" (o último agendado, RN-29); a
fila grande precisa saber o que está ocupado em cada dia, para achar as vagas do
meio. Só leitura.
"""

from __future__ import annotations

from datetime import UTC, datetime

from app.domain.publicacao.agendamento import instante_do_youtube
from app.models import Corte, PublicacaoShort, YoutubeVideoStat
from app.services import registro_do_lote
from sqlalchemy import select


async def horarios_marcados(plataforma: str, desde: datetime) -> list[datetime]:
    """Quando cada item desta plataforma vai (ou foi) ao ar, de `desde` em diante.

    A data marcada vale mais que a da publicação: no agendado, `publicado_em` é a
    hora em que o robô terminou. O mesmo vídeo na mesma hora (o lote que foi
    refeito) ocupa uma vaga só.
    """
    async with registro_do_lote.AsyncSessionLocal() as db:
        linhas = (
            await db.execute(
                select(
                    PublicacaoShort.alvo_id,
                    PublicacaoShort.agendado_para,
                    PublicacaoShort.publicado_em,
                ).where(
                    PublicacaoShort.plataforma == plataforma,
                    PublicacaoShort.estado.not_in(registro_do_lote.ESTADOS_SEM_VAGA),
                )
            )
        ).all()
    vagas = {(alvo, agendado or publicado) for alvo, agendado, publicado in linhas}
    return _de_utc([quando for _, quando in vagas if quando], desde)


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
