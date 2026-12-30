"""O envio avulso do TikTok, do corte ou do short, na mesma tabela dos lotes (RN-84).

Sem a linha, a data que o robô marcou não ocupava vaga: o próximo avulso recebia a mesma
hora, e o lote marcava outro vídeo em cima dela. A linha nasce quando o envio começa, porque
o upload leva minutos e outro pode sair nesse meio-tempo; o que falha no meio a apaga.

Nada daqui derruba o envio: gravar é o de menos perto do vídeo que já está no TikTok.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from uuid import uuid4

from app.database import AsyncSessionLocal
from app.domain.publicacao.agendamento import Agendamento
from app.domain.publicacao.publicacao import ModoPublicacao, Plataforma
from app.domain.publicacao.ritmo_publicacao import EstadoItem
from app.models import PublicacaoShort
from app.services import registro_do_lote
from sqlalchemy import select

logger = logging.getLogger(__name__)

SEM_FIM = "o envio começou e o app não viu o fim: confira no TikTok antes de enviar de novo"
ESPERA_NA_ABA = "a aba do TikTok está pronta: revise e clique em Publicar"
CONFERIR_NA_ABA = "o robô clicou em Publicar e não viu o resultado: confira na aba do TikTok"

# Os registros que o robô sobe AGORA: ainda não são pendência de ninguém.
_subindo: set[str] = set()
# O registro da aba que cada vídeo espera: é ele, e não outro do mesmo vídeo, que a vigília fecha.
_na_aba: dict[str, str] = {}


def esta_subindo(registro_id: str) -> bool:
    return registro_id in _subindo


async def reservar(
    alvo_id: str,
    agendamento: Agendamento | None,
    plataforma: Plataforma = Plataforma.TIKTOK_HORIZONTAL,
) -> str:
    """Segura a vaga enquanto o robô sobe. Devolve o id do registro deste envio."""
    registro_id = str(uuid4())
    _subindo.add(registro_id)
    try:
        async with AsyncSessionLocal() as db, db.begin():
            registro = _novo(registro_id, alvo_id, plataforma, agendamento)
            _mudar(registro, EstadoItem.PREPARANDO, SEM_FIM)
            db.add(registro)
    except Exception as exc:  # noqa: BLE001 — sem a reserva o envio segue, como antes dela
        logger.warning("[TikTokStudio] a vaga de %s nao foi reservada: %s", alvo_id[:8], exc)
    return registro_id


def o_robo_parou(registro_id: str) -> None:
    """Terminou, falhou ou foi interrompido: daqui em diante, linha sem fim é pendência."""
    _subindo.discard(registro_id)


async def soltar(registro_id: str) -> None:
    """O envio falhou antes de publicar: a vaga volta, e a tela já mostra o motivo."""
    try:
        await registro_do_lote.apagar(registro_id)
    except Exception as exc:  # noqa: BLE001 — o erro do robô é que tem de chegar à tela
        logger.warning("[TikTokStudio] a vaga %s nao foi solta: %s", registro_id[:8], exc)


async def concluir(
    registro_id: str,
    alvo_id: str,
    estado: EstadoItem,
    agendamento: Agendamento | None,
    detalhe: str = "",
    plataforma: Plataforma = Plataforma.TIKTOK_HORIZONTAL,
) -> None:
    """Como o roteiro terminou: publicado, ou à espera do operador na aba."""
    if estado is not EstadoItem.PUBLICADO:
        _na_aba[alvo_id] = registro_id
    try:
        async with AsyncSessionLocal() as db, db.begin():
            registro = await db.get(PublicacaoShort, registro_id)
            if registro is None:
                registro = _novo(registro_id, alvo_id, plataforma, agendamento)
                db.add(registro)
            # O "publiquei" dado durante o envio é do operador: a aba não o desfaz.
            if registro.publicado_em is None:
                _mudar(registro, estado, detalhe)
    except Exception as exc:  # noqa: BLE001 — o vídeo já saiu: aqui só se perde a vaga
        logger.warning("[TikTokStudio] a data de %s nao entrou na fila: %s", alvo_id[:8], exc)


async def encerrar_pela_vigilia(
    alvo_id: str, plataforma: Plataforma = Plataforma.TIKTOK_HORIZONTAL
) -> None:
    """A aba deste envio publicou: fecha o registro DELE, e nenhum outro do mesmo vídeo."""
    registro_id = _na_aba.pop(alvo_id, None)
    try:
        async with AsyncSessionLocal() as db, db.begin():
            registro = await db.get(PublicacaoShort, registro_id) if registro_id else None
            if registro is None:
                registro = _novo(str(uuid4()), alvo_id, plataforma, None)
                db.add(registro)
            if registro.publicado_em is None:  # cancelado também: o post está no ar
                _mudar(registro, EstadoItem.PUBLICADO, "")
    except Exception as exc:  # noqa: BLE001 — o post já está no ar
        logger.warning("[TikTokStudio] a pendencia de %s nao fechou: %s", alvo_id[:8], exc)


async def encerrar_a_mao(corte_id: str) -> None:
    """O "publiquei" da linha do corte: fecha o que ele esperava, ou nasce aqui sem data.

    O que falhou ou foi cancelado não é este post: reaproveitá-lo traria a data velha.
    """
    try:
        async with AsyncSessionLocal() as db, db.begin():
            registros = await db.scalars(
                select(PublicacaoShort)
                .where(
                    PublicacaoShort.alvo_id == corte_id,
                    PublicacaoShort.plataforma == Plataforma.TIKTOK_HORIZONTAL.value,
                    PublicacaoShort.estado.not_in(registro_do_lote.ESTADOS_SEM_VAGA),
                )
                .order_by(PublicacaoShort.criado_em.desc())
            )
            deste_corte = list(registros)
            # Só o envio mais novo: se ele já publicou, um mais antigo à espera é outra história.
            if deste_corte and deste_corte[0].publicado_em is None:
                _mudar(deste_corte[0], EstadoItem.PUBLICADO, registro_do_lote.CONFIRMADO_A_MAO)
            elif not deste_corte:
                registro = _novo(str(uuid4()), corte_id, Plataforma.TIKTOK_HORIZONTAL, None)
                _mudar(registro, EstadoItem.PUBLICADO, registro_do_lote.CONFIRMADO_A_MAO)
                db.add(registro)
    except Exception as exc:  # noqa: BLE001 — a marca do corte já está gravada
        logger.warning("[TikTokStudio] a pendencia de %s nao fechou: %s", corte_id[:8], exc)


def _mudar(registro: PublicacaoShort, estado: EstadoItem, detalhe: str) -> None:
    registro.estado, registro.detalhe = estado.value, detalhe
    if estado is EstadoItem.PUBLICADO:
        registro.publicado_em = datetime.utcnow()


def _novo(
    registro_id: str, alvo_id: str, plataforma: Plataforma, agendamento: Agendamento | None
) -> PublicacaoShort:
    quando = agendamento.quando.astimezone(UTC).replace(tzinfo=None) if agendamento else None
    do_corte = plataforma is Plataforma.TIKTOK_HORIZONTAL
    return PublicacaoShort(
        id=registro_id,
        alvo_tipo=registro_do_lote.ALVO_CORTE if do_corte else registro_do_lote.ALVO_SHORT,
        alvo_id=alvo_id,
        plataforma=plataforma.value,
        modo=ModoPublicacao.ASSISTIDO.value,
        agendado_para=quando,
    )
