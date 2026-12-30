"""O sentimento dos comentários no ranking de lives, em lote (F-052, D-1270).

A nota vem da IA que o canal escolheu para o ranking (RN-89), uma chamada por live, e só
se refaz quando likes ou comentários mudaram de forma relevante desde ela (RN-45). O lote
para no primeiro aviso de limite da assinatura, ou com a IA suspensa (RN-52), e a live
cuja chamada falha fica com a nota que já tinha.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
from dataclasses import dataclass, replace
from datetime import datetime

from app.config import settings
from app.domain.compartilhado.erros import ConfiguracaoAusente, ServicoExternoFalhou
from app.domain.compartilhado.gerador_ia import PedidoIA
from app.domain.live_candidata.ranking_lives import (
    SENTIMENTO_NEUTRO,
    mudou_de_forma_relevante,
)
from app.infrastructure.causa_da_falha import ErroDoCli
from app.infrastructure.claude_cli_erros import LimiteDoClaude
from app.infrastructure.disjuntor_ia import IaSuspensa
from app.infrastructure.gerador_ia import gerador_para
from app.infrastructure.youtube_data_api import (
    ComentarioTopo,
    VideoStats,
    buscar_top_comentarios,
)
from app.models import LiveCandidata
from app.services.canal import ia_por_etapa, prompts_utilitarios
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

_ETAPA = "sentimento-ranking"
# O Claude diz que o limite acabou; o Gemini só o mostra falhando, até o disjuntor suspender.
_LIMITE = (LimiteDoClaude, IaSuspensa)


@dataclass(frozen=True)
class NotaDeSentimento:
    """A nota de uma live. `score` None = sem sinal (D-1000)."""

    score: float | None = None
    destaques: tuple[str, ...] = ()
    avaliado_em: datetime | None = None
    # Os números da live no momento da nota, para medir a mudança desde ela (RN-45).
    likes: int | None = None
    comentarios: int | None = None
    # O lote parou no limite da IA antes de chegar nesta live.
    pendente: bool = False

    def gravar_em(self, candidata: LiveCandidata) -> None:
        candidata.sentimento_score = SENTIMENTO_NEUTRO if self.score is None else self.score
        candidata.sentimento_destaques = json.dumps(self.destaques, ensure_ascii=False)
        candidata.sentimento_avaliado_em = self.avaliado_em
        candidata.sentimento_likes = self.likes
        candidata.sentimento_comentarios = self.comentarios
        candidata.sentimento_pendente = self.pendente

    def ainda_vale(self, stats: VideoStats | None) -> bool:
        """A nota serve para os números de agora? (RN-45)"""
        if self.score is None:
            return False
        # O YouTube não devolveu os números: não dá para dizer que a live mudou.
        if stats is None:
            return True
        return not (
            mudou_de_forma_relevante(self.likes, stats.likes)
            or mudou_de_forma_relevante(self.comentarios, stats.comentarios)
        )


SEM_SINAL = NotaDeSentimento()


async def notas_gravadas(db: AsyncSession, video_ids: list[str]) -> dict[str, NotaDeSentimento]:
    """As notas que a IA já deu a estas lives; a neutra por falta de sinal não entra."""
    res = await db.execute(
        select(LiveCandidata).where(
            LiveCandidata.video_id.in_(video_ids),
            LiveCandidata.sentimento_avaliado_em.is_not(None),
        )
    )
    return {
        c.video_id: NotaDeSentimento(
            score=c.sentimento_score,
            destaques=tuple(json.loads(c.sentimento_destaques or "[]")),
            avaliado_em=c.sentimento_avaliado_em,
            likes=c.sentimento_likes,
            comentarios=c.sentimento_comentarios,
        )
        for c in res.scalars()
    }


async def avaliar_sentimento_dos_comentarios(
    comentarios: list[ComentarioTopo],
) -> tuple[float | None, list[str]]:
    """Manda os comentários para a IA e devolve (score 0-10, destaques).

    Sem comentários, ou com a IA falhando, devolve `None`: sem sinal (D-1000).
    O limite da assinatura sobe como veio, para o lote parar (D-1270)."""
    if not comentarios:
        return None, []

    linhas = []
    for idx, c in enumerate(comentarios, start=1):
        texto = (c.texto or "").replace("\n", " ").strip()
        if not texto:
            continue
        linhas.append(f"[{idx}] (👍 {c.likes}) {texto[:280]}")
    if not linhas:
        return None, []

    prompt = prompts_utilitarios.resolver_prompt(_ETAPA).format(comentarios="\n".join(linhas))

    ia = ia_por_etapa.escolher(ia_por_etapa.Etapa.SENTIMENTO)
    modelos = prompts_utilitarios.modelos_do_prompt(_ETAPA)  # (Claude, Gemini)
    # Varredura de fundo: cede a vez para o editor na fila do CLI. Sem isso o lote inteiro
    # (25 chamadas no mesmo segundo, medido em 29/08) entra na frente de quem está
    # trabalhando.
    pedido = PedidoIA(_ETAPA, modelos[0], modelos[-1], em_segundo_plano=True)
    try:
        return _nota_da_resposta(await gerador_para(ia).gerar_json(prompt, pedido))
    except _LIMITE:
        raise
    # ValueError: a resposta veio sem JSON (`RespostaSemJson`) ou sem nota válida.
    # Os dois do meio são os da API da Anthropic, para quem a usa no lugar do CLI (D-720).
    except (ErroDoCli, ServicoExternoFalhou, ConfiguracaoAusente, ValueError) as exc:
        logger.warning("[Ranking] Sentimento pela IA falhou (%s) — sem sinal", exc)
        return None, []


def _nota_da_resposta(bruto: dict) -> tuple[float, list[str]]:
    """(score 0-10, destaques) da resposta da IA; `ValueError` sem nota válida."""
    try:
        score = float(bruto["score"])
        destaques = [str(d).strip() for d in (bruto.get("destaques") or []) if str(d).strip()]
    except (KeyError, TypeError) as exc:
        raise ValueError(f"resposta sem nota válida: {exc!r}") from exc
    if not math.isfinite(score):
        raise ValueError(f"resposta sem nota válida: {score}")
    return max(0.0, min(10.0, score)), destaques[:3]


class LoteDeSentimentos:
    """As notas de uma geração do ranking, valendo para todas as janelas dela.

    As janelas se sobrepõem: cada live é avaliada uma vez por lote, e o limite que
    parou uma janela para as seguintes também.
    """

    def __init__(self) -> None:
        self.parou_no_limite = False
        self._notas: dict[str, NotaDeSentimento] = {}
        # O aviso de limite de uma chamada precisa chegar antes de a próxima sair.
        self._vez = asyncio.Semaphore(max(1, settings.claude_cli_max_concurrent))

    async def avaliar(
        self,
        video_ids: list[str],
        gravadas: dict[str, NotaDeSentimento],
        stats: dict[str, VideoStats],
    ) -> dict[str, NotaDeSentimento]:
        """A nota de cada live; a que vale, ou não deu para refazer, é a gravada."""
        faltam = [vid for vid in video_ids if vid not in self._notas]
        notas = await asyncio.gather(
            *(
                self._avaliar_uma(vid, gravadas.get(vid, SEM_SINAL), stats.get(vid))
                for vid in faltam
            )
        )
        self._notas.update(zip(faltam, notas, strict=True))
        return {vid: self._notas[vid] for vid in video_ids}

    async def _avaliar_uma(
        self, video_id: str, gravada: NotaDeSentimento, stats: VideoStats | None
    ) -> NotaDeSentimento:
        if gravada.ainda_vale(stats):
            return gravada
        if self.parou_no_limite:
            return replace(gravada, pendente=True)
        try:
            return await self._refazer(video_id, gravada, stats)
        # Qualquer erro (rede inclusive) fica nesta live: o `gather` não cancela as
        # outras, que seguiriam chamando a IA para um lote que já morreu.
        except Exception as exc:  # noqa: BLE001
            logger.warning("[Ranking] falha ao avaliar %s: %r", video_id, exc)
            return gravada

    async def _refazer(
        self, video_id: str, gravada: NotaDeSentimento, stats: VideoStats | None
    ) -> NotaDeSentimento:
        comentarios = await buscar_top_comentarios(
            video_id, max_comentarios=settings.ranking_max_comentarios_por_live
        )
        if not comentarios:
            return SEM_SINAL

        async with self._vez:
            if self.parou_no_limite:
                return replace(gravada, pendente=True)
            try:
                score, destaques = await avaliar_sentimento_dos_comentarios(comentarios)
            except _LIMITE as exc:
                self.parou_no_limite = True
                logger.warning("[Ranking] lote parado no limite da IA: %s", exc)
                return replace(gravada, pendente=True)
        if score is None:
            return gravada
        return NotaDeSentimento(
            score,
            tuple(destaques),
            avaliado_em=datetime.utcnow(),
            likes=stats.likes if stats else None,
            comentarios=stats.comentarios if stats else None,
        )
