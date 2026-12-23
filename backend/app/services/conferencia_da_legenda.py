"""A conferência da legenda dos shorts prontos (RN-58).

Ouve o MP4 já renderizado com a transcrição deste computador e compara o instante de
cada palavra com o da legenda queimada nele. Roda sozinha depois do render final e, a
pedido, nos shorts que já existiam.

É uma fila em memória com um short por vez: a transcrição pesa, e o render espera pela
mesma vez. Reiniciar o app (o que a troca de canal também exige) esvazia a fila; quem
não foi medido volta a "não conferida".
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from app.config import settings
from app.core.channel_paths import resolver_do_projeto
from app.database import AsyncSessionLocal
from app.domain.short.conferencia_da_legenda import (
    Motivo,
    Situacao,
    Veredito,
    conferir,
    palavras_das_captions,
)
from app.domain.short.transcricao_fiel import normalizar_palavras
from app.infrastructure import asr_local, legenda_do_render
from app.models import ConferenciaDaLegenda, Corte, Short, StatusShort
from app.services.tasks import fire_and_forget
from app.services.transcricao_fiel import FONTE_ASR
from sqlalchemy import select

logger = logging.getLogger(__name__)

NAO_CONFERIDA = "nao_conferida"
DESATUALIZADA = "desatualizada"
NA_FILA = "na_fila"
CONFERINDO = "conferindo"


@dataclass
class _Rodada:
    fila: list[str] = field(default_factory=list)
    atual: str | None = None
    feitos: int = 0
    tarefa: asyncio.Task | None = None


_rodada = _Rodada()


def pedir(short_ids: list[str]) -> int:
    """Põe os shorts na fila e devolve quantos entraram; quem já esperava não repete."""
    global _rodada
    if _rodada.tarefa is None or _rodada.tarefa.done():
        _rodada = _Rodada()
    novos = [i for i in dict.fromkeys(short_ids) if i not in _rodada.fila]
    _rodada.fila += novos
    if _rodada.fila and _rodada.tarefa is None:
        _rodada.tarefa = fire_and_forget(_rodar(_rodada), name="conferencia-da-legenda")
    return len(novos)


def parar() -> None:
    """Esvazia a fila e interrompe a medida em curso; o que já foi medido fica."""
    global _rodada
    if _rodada.tarefa is not None:
        _rodada.tarefa.cancel()
    # Rodada nova já: a cancelada leva um instante para sair, e um pedido feito nesse
    # meio-tempo entraria numa fila que ninguém mais lê.
    _rodada = _Rodada()


async def _rodar(rodada: _Rodada) -> None:
    try:
        while rodada.fila:
            rodada.atual = rodada.fila.pop(0)
            try:
                await _conferir_short(rodada.atual)
            except Exception:  # noqa: BLE001 — um short com defeito não para os outros
                logger.exception("[ConferenciaDaLegenda] short=%s falhou", rodada.atual[:8])
            rodada.feitos += 1
    finally:
        rodada.atual = None


async def _conferir_short(short_id: str) -> None:
    video = await _video_do_short(short_id)
    if video is None:
        return
    # A assinatura é a de ANTES de ouvir: se o short for renderizado no meio, o
    # resultado já nasce desatualizado em vez de valer para o arquivo novo.
    arquivo = legenda_do_render.assinatura(video)
    veredito, fonte = await _medir(video)
    async with AsyncSessionLocal() as db:
        await db.merge(
            ConferenciaDaLegenda(
                short_id=short_id,
                arquivo=arquivo,
                situacao=veredito.situacao.value,
                motivo=veredito.motivo.value if veredito.motivo else "",
                desvio_ms=veredito.desvio_ms,
                padrao=veredito.padrao.value if veredito.padrao else "",
                comeca_em_seg=veredito.comeca_em_seg,
                palavras_casadas=veredito.palavras_casadas,
                palavras_da_legenda=veredito.palavras_da_legenda,
                fonte_da_legenda=fonte,
                conferido_em=datetime.utcnow(),
            )
        )
        await db.commit()
    logger.info(
        "[ConferenciaDaLegenda] short=%s %s desvio=%d ms (%d de %d palavras)",
        short_id[:8],
        veredito.situacao.value,
        veredito.desvio_ms,
        veredito.palavras_casadas,
        veredito.palavras_da_legenda,
    )


async def _video_do_short(short_id: str) -> Path | None:
    """O MP4 do short, ou `None` se o short sumiu ou nunca foi renderizado."""
    async with AsyncSessionLocal() as db:
        linha = (
            await db.execute(
                select(Short.arquivo_short_path, Corte.projeto_id)
                .join(Corte, Corte.id == Short.corte_id)
                .where(Short.id == short_id)
            )
        ).first()
    if linha is None or not linha.arquivo_short_path:
        return None
    return resolver_do_projeto(linha.arquivo_short_path, linha.projeto_id)


async def _medir(video: Path) -> tuple[Veredito, str]:
    """O veredito e de onde veio a legenda. Sem medida nunca vira "sincronizada"."""
    if not video.is_file():
        return _sem_medida(Motivo.SEM_ARQUIVO), ""
    legenda = legenda_do_render.ler(video)
    if legenda is None:
        return _sem_medida(Motivo.SEM_REFERENCIA), ""
    if not legenda.captions:
        return _sem_medida(Motivo.SEM_LEGENDA), legenda.fonte
    if not settings.asr_local_habilitado:
        return _sem_medida(Motivo.TRANSCRICAO_DESLIGADA), legenda.fonte
    if not asr_local.instalado():
        return _sem_medida(Motivo.TRANSCRICAO_NAO_INSTALADA), legenda.fonte

    ouvidas = await asr_local.transcrever_palavras(video)
    if ouvidas is None:
        return _sem_medida(Motivo.TRANSCRICAO_FALHOU), legenda.fonte
    veredito = conferir(palavras_das_captions(legenda.captions), normalizar_palavras(ouvidas))
    return veredito, legenda.fonte


def _sem_medida(motivo: Motivo) -> Veredito:
    return Veredito(Situacao.SEM_MEDIDA, motivo)


async def listar() -> dict:
    """A situação de cada short renderizado e o andamento da fila."""
    async with AsyncSessionLocal() as db:
        linhas = (
            await db.execute(
                select(Short.id, Short.arquivo_short_path, Corte.projeto_id, ConferenciaDaLegenda)
                .join(Corte, Corte.id == Short.corte_id)
                .outerjoin(ConferenciaDaLegenda, ConferenciaDaLegenda.short_id == Short.id)
                .where(Short.status == StatusShort.RENDERIZADO)
                .where(Short.arquivo_short_path != "")
            )
        ).all()
    return {
        "shorts": [
            _descrever(
                linha.id,
                linha.ConferenciaDaLegenda,
                resolver_do_projeto(linha.arquivo_short_path, linha.projeto_id),
            )
            for linha in linhas
        ],
        "conferindo": _rodada.atual is not None or bool(_rodada.fila),
        "feitos": _rodada.feitos,
        "total": _rodada.feitos + len(_rodada.fila) + (1 if _rodada.atual else 0),
    }


def _descrever(short_id: str, gravada: ConferenciaDaLegenda | None, video: Path) -> dict:
    situacao = _situacao(short_id, gravada, video)
    # Os números só valem para o arquivo que está em disco.
    if gravada is None or situacao != gravada.situacao:
        gravada = ConferenciaDaLegenda(
            motivo="",
            desvio_ms=0,
            padrao="",
            comeca_em_seg=0.0,
            palavras_casadas=0,
            palavras_da_legenda=0,
            fonte_da_legenda="",
        )
    return {
        "short_id": short_id,
        "situacao": situacao,
        "motivo": gravada.motivo,
        "desvio_ms": gravada.desvio_ms,
        "padrao": gravada.padrao,
        "comeca_em_seg": gravada.comeca_em_seg,
        "palavras_casadas": gravada.palavras_casadas,
        "palavras_da_legenda": gravada.palavras_da_legenda,
        "fonte_da_legenda": gravada.fonte_da_legenda,
        # A legenda da transcrição deste computador já é a melhor que o render faz.
        # A do YouTube e a de um render antigo ainda têm o que ganhar.
        "renderizar_resolve": situacao == Situacao.FORA and gravada.fonte_da_legenda != FONTE_ASR,
    }


def _situacao(short_id: str, gravada: ConferenciaDaLegenda | None, video: Path) -> str:
    if short_id == _rodada.atual:
        return CONFERINDO
    if short_id in _rodada.fila:
        return NA_FILA
    if gravada is None:
        return NAO_CONFERIDA
    if gravada.arquivo != legenda_do_render.assinatura(video):
        return DESATUALIZADA
    return gravada.situacao
