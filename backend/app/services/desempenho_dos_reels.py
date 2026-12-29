"""Lê, uma vez por dia, os números dos Reels da conta do canal (RN-87).

Só LÊ: nada aqui publica, e nenhuma falha daqui chega à publicação, que usa outro
caminho. Sem a permissão de insights o app segue publicando, e a tela diz o que falta.

A conta é a gravada no canal (RN-31). Diferente do envio, a leitura não aprende conta:
o token do `.env` é um só para o app, e um canal sem Instagram leria os Reels do outro.
"""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from app.core import channel_paths
from app.database import AsyncSessionLocal
from app.domain.publicacao.medida_do_reel import (
    ACOMPANHAR_POR,
    Leitura,
    ainda_pode_medir,
    precisa_ler,
    views_na_idade,
)
from app.domain.publicacao.publicacao import Plataforma
from app.infrastructure import instagram_graph, instagram_insights
from app.infrastructure.instagram_graph import FALHAS_DA_API, ErroDoInstagram
from app.infrastructure.instagram_insights import ReelNaConta
from app.models import LeituraDoReel, PublicacaoShort, ReelDoInstagram
from app.services import conta_do_destino, instagram_api, sincronizacao
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

INTERVALO_SEG = 24 * 3600
# Depois da do YouTube (60 s), para o boot não disparar as duas juntas.
ESPERA_INICIAL_SEG = 120
TIMEOUT_SEG = 900
# Um Reel recusado pode ser caso dele; três seguidos, sem nenhum lido, é o token.
RECUSAS_PARA_DESISTIR = 3


class Situacao(StrEnum):
    SEM_TOKEN = "sem_token"
    SEM_CONTA = "sem_conta"
    CANAL_TROCADO = "canal_trocado"
    CONTA_DIVERGENTE = "conta_divergente"
    FALTA_PERMISSAO = "falta_permissao"
    TOKEN_RECUSADO = "token_recusado"
    LIMITE_DE_USO = "limite_de_uso"
    FALHOU = "falhou"
    OK = "ok"


MENSAGENS = {
    Situacao.SEM_TOKEN: "",
    Situacao.OK: "",
    Situacao.SEM_CONTA: (
        "A leitura dos Reels começa depois do primeiro Reel publicado neste canal pela API do "
        "Instagram; os do robô não contam para isso."
    ),
    Situacao.CANAL_TROCADO: (
        "O canal foi trocado. Feche e abra o app para ler os Reels do canal novo."
    ),
    Situacao.CONTA_DIVERGENTE: (
        "O token do Instagram é de outra conta, e não a deste canal. Nada foi lido."
    ),
    Situacao.FALTA_PERMISSAO: (
        "Falta ao token do Instagram a permissão de ler estatísticas "
        "(instagram_business_manage_insights)."
    ),
    Situacao.TOKEN_RECUSADO: "O Instagram não aceita mais o token: ele venceu ou foi trocado.",
    Situacao.LIMITE_DE_USO: (
        "O Instagram limitou as consultas por hoje, e parte dos Reels não foi lida. O app "
        "continua na próxima vez."
    ),
}


class LeituraParada(Exception):
    """A rodada não pode seguir. A mensagem é do app: a da Meta pode citar o token."""

    def __init__(self, situacao: Situacao, mensagem: str = "") -> None:
        super().__init__(mensagem or MENSAGENS[situacao])
        self.situacao = situacao


@dataclass(frozen=True)
class EstadoDaLeitura:
    situacao: Situacao
    mensagem: str
    lendo: bool
    ultima_leitura_em: datetime | None
    medidos: int
    aguardando: int
    sem_medida: int
    # Só o caminho: trocar o token exige apagar este arquivo, que vence o `.env`.
    arquivo_do_token: str


@dataclass(frozen=True)
class ReelMedido:
    midia_id: str
    short_id: str
    publicado_em: datetime
    views: int


# Em memória de propósito: a rodada de depois do boot a repõe, e a causa é a de agora.
_ultima_parada: LeituraParada | None = None
# A conta do canal quando ela aconteceu: esquecida a conta, a parada não diz nada da nova.
_conta_da_parada = ""
_uma_por_vez = asyncio.Lock()


def _da_falha(exc: Exception) -> LeituraParada:
    if isinstance(exc, ErroDoInstagram):
        if instagram_insights.token_recusado(exc):
            return LeituraParada(Situacao.TOKEN_RECUSADO)
        if instagram_insights.falta_a_permissao(exc):
            return LeituraParada(Situacao.FALTA_PERMISSAO)
        if instagram_insights.limite_de_uso(exc):
            return LeituraParada(Situacao.LIMITE_DE_USO)
        motivo = f"o Instagram recusou a leitura (erro {exc.codigo})"
    elif isinstance(exc, (*FALHAS_DA_API, TimeoutError)):
        motivo = "não houve resposta do Instagram"
    else:
        motivo = "houve um erro no app, e o detalhe está no log"
    return LeituraParada(
        Situacao.FALHOU, f"Os Reels não foram lidos: {motivo}. O app tenta de novo na próxima vez."
    )


def _impedimento() -> Situacao | None:
    """O que já se sabe sem falar com a Meta. A conta vem antes do token de propósito:
    `token_atual` copia o do `.env` para a pasta do canal, e o canal sem conta não o usa."""
    if sincronizacao.canal_no_disco() != sincronizacao.canal_do_processo():
        return Situacao.CANAL_TROCADO
    if not instagram_api.configurado():
        return Situacao.SEM_TOKEN
    if not conta_do_destino.conta_gravada("instagram"):
        return Situacao.SEM_CONTA
    return None


def _entrar() -> tuple[str, str]:
    """`(token, conta)`, só depois de confirmar que o token é da conta do canal (RN-31)."""
    impedimento = _impedimento()
    if impedimento:
        raise LeituraParada(impedimento)
    token = instagram_api.token_atual()
    conta, _usuario = instagram_graph.quem_sou(token)
    if conta != conta_do_destino.conta_gravada("instagram"):
        raise LeituraParada(Situacao.CONTA_DIVERGENTE)
    return token, conta


def _sem_barra(url: str) -> str:
    return url.split("?")[0].rstrip("/")


async def _shorts_por_link(db: AsyncSession) -> dict[str, str]:
    """`{link: short}` do que o app publicou; link repetido em dois shorts não prova nada."""
    linhas = await db.execute(
        select(PublicacaoShort.url, PublicacaoShort.alvo_id).where(
            PublicacaoShort.plataforma == Plataforma.INSTAGRAM_REELS.value,
            PublicacaoShort.alvo_tipo == "short",
            PublicacaoShort.url != "",
        )
    )
    donos: dict[str, set[str]] = defaultdict(set)
    for url, alvo in linhas:
        donos[_sem_barra(url)].add(alvo)
    return {url: next(iter(alvos)) for url, alvos in donos.items() if len(alvos) == 1}


async def _guardar_reels(conta: str, reels: list[ReelNaConta]) -> None:
    async with AsyncSessionLocal() as db, db.begin():
        shorts = await _shorts_por_link(db)
        for reel in reels:
            linha = await db.get(ReelDoInstagram, reel.midia_id)
            if linha is None:
                linha = ReelDoInstagram(midia_id=reel.midia_id, short_id="")
                db.add(linha)
            linha.conta_id = conta
            linha.permalink = reel.permalink
            linha.publicado_em = reel.publicado_em
            linha.short_id = linha.short_id or shorts.get(_sem_barra(reel.permalink), "")


async def _ultimas_leituras() -> dict[str, datetime]:
    async with AsyncSessionLocal() as db:
        linhas = await db.execute(
            select(LeituraDoReel.midia_id, func.max(LeituraDoReel.lido_em)).group_by(
                LeituraDoReel.midia_id
            )
        )
        return {midia: quando for midia, quando in linhas}


async def _guardar_leitura(midia_id: str, numeros: dict[str, int | None]) -> None:
    async with AsyncSessionLocal() as db, db.begin():
        db.add(LeituraDoReel(midia_id=midia_id, lido_em=datetime.utcnow(), **numeros))


async def _ler_numeros(token: str, reels: list[ReelNaConta], *, leu_ha_pouco: bool) -> None:
    """Um Reel que falha não impede os outros; token recusado ou sem permissão, sim.

    `leu_ha_pouco`: outros Reels já foram lidos hoje, então a permissão existe e a recusa
    é caso do Reel, não do token.
    """
    lidos = 0
    falhas: list[Exception] = []
    for reel in reels:
        try:
            numeros = await asyncio.to_thread(
                instagram_insights.numeros_do_reel, token, reel.midia_id
            )
        except FALHAS_DA_API as exc:
            falhas.append(exc)
            parada = _da_falha(exc)
            if parada.situacao in (Situacao.TOKEN_RECUSADO, Situacao.LIMITE_DE_USO):
                raise parada from exc
            if not lidos and len(falhas) >= RECUSAS_PARA_DESISTIR:
                break
            continue
        # Sem views não há o que medir: a Meta ainda não processou o Reel recém-publicado.
        if numeros.get("views") is not None:
            await _guardar_leitura(reel.midia_id, numeros)
        lidos += 1
    if not falhas:
        return
    if not lidos and not leu_ha_pouco:
        raise _da_falha(falhas[0]) from falhas[0]
    logger.info("[Instagram] %d de %d Reels não foram lidos", len(reels) - lidos, len(reels))
    raise LeituraParada(
        Situacao.OK,
        f"Nesta rodada o Instagram não deu os números de {len(reels) - lidos} de {len(reels)} Reels. "
        "O app tenta de novo na próxima vez.",
    )


async def _ler_a_conta() -> None:
    token, conta = await asyncio.to_thread(_entrar)
    agora = datetime.utcnow()
    reels = await asyncio.to_thread(
        instagram_insights.reels_desde, token, conta, agora - ACOMPANHAR_POR
    )
    await _guardar_reels(conta, reels)
    ultimas = await _ultimas_leituras()
    pendentes = [r for r in reels if precisa_ler(r.publicado_em, ultimas.get(r.midia_id), agora)]
    leu_ha_pouco = any(r.midia_id in ultimas and r not in pendentes for r in reels)
    await _ler_numeros(token, pendentes, leu_ha_pouco=leu_ha_pouco)


async def ler_reels() -> None:
    """Uma rodada. Não levanta: o que impediu fica no estado, para a tela dizer."""
    global _ultima_parada, _conta_da_parada
    async with _uma_por_vez:
        try:
            _conta_da_parada = conta_do_destino.conta_gravada("instagram")
            async with asyncio.timeout(TIMEOUT_SEG):
                await _ler_a_conta()
        except LeituraParada as parada:
            _ultima_parada = parada
        except Exception as exc:  # noqa: BLE001 — o laço de fundo não pode morrer
            _ultima_parada = _da_falha(exc)
            # O tipo e o código bastam: o texto da Meta não vai para o log.
            logger.warning(
                "[Instagram] leitura dos Reels parou: %s (codigo %s)",
                type(exc).__name__,
                getattr(exc, "codigo", "-"),
            )
        else:
            _ultima_parada = None


async def ler_periodicamente() -> None:
    """O laço de fundo: uma rodada pouco depois do boot e outra por dia."""
    await asyncio.sleep(ESPERA_INICIAL_SEG)
    while True:
        await ler_reels()
        await asyncio.sleep(INTERVALO_SEG)


async def _reels_e_leituras() -> list[tuple[ReelDoInstagram, list[Leitura]]]:
    """Os Reels da conta do canal, cada um com o que já foi lido dele."""
    conta = conta_do_destino.conta_gravada("instagram")
    async with AsyncSessionLocal() as db:
        reels = await db.scalars(select(ReelDoInstagram).where(ReelDoInstagram.conta_id == conta))
        leituras: dict[str, list[Leitura]] = defaultdict(list)
        for linha in await db.scalars(select(LeituraDoReel)):
            leituras[linha.midia_id].append(Leitura(linha.lido_em, linha.views))
        return [(reel, leituras[reel.midia_id]) for reel in reels]


def _medidos(lista: list[tuple[ReelDoInstagram, list[Leitura]]]) -> list[ReelMedido]:
    com_medida = []
    for reel, leituras in lista:
        views = views_na_idade(reel.publicado_em, leituras)
        if views is not None:
            com_medida.append(ReelMedido(reel.midia_id, reel.short_id, reel.publicado_em, views))
    return com_medida


async def medir_reels() -> list[ReelMedido]:
    """Os Reels da conta do canal com as views na idade fixa; quem não tem a medida fica fora."""
    return _medidos(await _reels_e_leituras())


async def estado() -> EstadoDaLeitura:
    """O que a tela mostra. Não fala com a Meta."""
    situacao, mensagem = Situacao.OK, ""
    impedimento = _impedimento()
    if impedimento:
        situacao, mensagem = impedimento, MENSAGENS[impedimento]
    elif _ultima_parada and _conta_da_parada == conta_do_destino.conta_gravada("instagram"):
        situacao, mensagem = _ultima_parada.situacao, str(_ultima_parada)
    lista = await _reels_e_leituras()
    medidos = {reel.midia_id for reel in _medidos(lista)}
    agora = datetime.utcnow()
    aguardando = sum(
        reel.midia_id not in medidos and ainda_pode_medir(reel.publicado_em, leituras, agora)
        for reel, leituras in lista
    )
    return EstadoDaLeitura(
        situacao=situacao,
        mensagem=mensagem,
        lendo=_uma_por_vez.locked(),
        ultima_leitura_em=max((x.lido_em for _, lidas in lista for x in lidas), default=None),
        medidos=len(medidos),
        aguardando=aguardando,
        sem_medida=len(lista) - len(medidos) - aguardando,
        arquivo_do_token=str(channel_paths.active_channel_root() / instagram_api.ARQUIVO_DO_TOKEN),
    )
