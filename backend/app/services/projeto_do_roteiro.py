"""O projeto que já nasceu do roteiro de um tema, e em que pé ele está (RN-69)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from app.core.channel_paths import resolver_do_projeto
from app.domain.passagem.montagem import ItemDaMontagem
from app.domain.passagem.video_montado import VideoMontado
from app.models import Projeto, StatusProjeto
from app.services.progresso_do_projeto import ultimo_do_projeto
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

EM_ANDAMENTO = (StatusProjeto.PENDENTE, StatusProjeto.BAIXANDO, StatusProjeto.TRANSCREVENDO)


class SituacaoDoVideo(StrEnum):
    MONTANDO = "montando"
    PRONTO = "pronto"
    FALHOU = "falhou"
    # O Limpar apagou o arquivo; o projeto e os cortes continuam.
    SEM_ARQUIVO = "sem_arquivo"


@dataclass(frozen=True)
class VideoDoTema:
    projeto_id: str
    situacao: SituacaoDoVideo
    # Por que falhou; vazio nas outras situações.
    motivo: str
    # Se é o vídeo do roteiro como está agora, ou de um anterior.
    do_roteiro_atual: bool
    # Enquanto monta: de 0 a 100, e o que está fazendo.
    progresso: float
    passo: str


def situacao_do_video(projeto: Projeto) -> SituacaoDoVideo:
    if projeto.status in EM_ANDAMENTO:
        return SituacaoDoVideo.MONTANDO
    if projeto.status == StatusProjeto.ERRO:
        return SituacaoDoVideo.FALHOU
    if (
        projeto.arquivo_video_path
        and resolver_do_projeto(projeto.arquivo_video_path, projeto.id).is_file()
    ):
        return SituacaoDoVideo.PRONTO
    return SituacaoDoVideo.SEM_ARQUIVO


def falta_montar(projeto: Projeto) -> bool:
    return situacao_do_video(projeto) in (SituacaoDoVideo.FALHOU, SituacaoDoVideo.SEM_ARQUIVO)


async def projeto_do_roteiro(
    db: AsyncSession, tema_id: str, itens: Sequence[ItemDaMontagem]
) -> Projeto | None:
    return next((p for p, montado in await _montados(db) if montado.e_de(tema_id, itens)), None)


async def video_do_tema(
    db: AsyncSession, tema_id: str, itens: Sequence[ItemDaMontagem]
) -> VideoDoTema | None:
    """O vídeo deste roteiro; se ele ainda não tem um, o último que o tema gerou."""
    do_tema = [(p, montado) for p, montado in await _montados(db) if montado.tema_id == tema_id]
    if not do_tema:
        return None
    atual = next((p for p, montado in do_tema if montado.e_de(tema_id, itens)), None)
    projeto = atual or do_tema[0][0]
    situacao = situacao_do_video(projeto)
    agora = ultimo_do_projeto(projeto.id) if situacao is SituacaoDoVideo.MONTANDO else {}
    return VideoDoTema(
        projeto_id=projeto.id,
        situacao=situacao,
        motivo=projeto.erro_msg if situacao is SituacaoDoVideo.FALHOU else "",
        do_roteiro_atual=atual is not None,
        progresso=agora.get("progresso", 0),
        passo=agora.get("mensagem", ""),
    )


async def _montados(db: AsyncSession) -> list[tuple[Projeto, VideoMontado]]:
    """Os vídeos montados do canal, o mais novo primeiro."""
    projetos = await db.scalars(
        select(Projeto).where(Projeto.montagem.is_not(None)).order_by(Projeto.criado_em.desc())
    )
    return [(p, VideoMontado.do_json(p.montagem or "")) for p in projetos]
