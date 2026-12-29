"""As publicações que pararam no meio: listar, dispensar e retomar (RN-54, #579).

A fila só mostrava o lote que está na memória. Quando o backend reiniciava, ou um
lote novo tomava o lugar, o "sua vez" do anterior sumia da tela e ficava parado em
`publicacoes_shorts`. Aqui a lista sai do banco, e o que decide se a pendência ainda
está viva mora no domínio (`pendencia.situacao_da_pendencia`).
"""

from __future__ import annotations

from datetime import UTC, datetime

from app.database import AsyncSessionLocal
from app.domain.compartilhado.erros import NaoEncontrado, PedidoInvalido
from app.domain.publicacao.agendamento import Agendamento
from app.domain.publicacao.pendencia import (
    ESTADOS_PENDENTES,
    PRAZO_EM_DIAS,
    SituacaoDaPendencia,
    idade_em_dias,
    situacao_da_pendencia,
)
from app.domain.publicacao.publicacao import LIMITES, Plataforma
from app.models import Corte, PublicacaoShort
from app.services import avulso_na_fila, envio_unico, publicacao_lote, registro_do_lote
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# (alvo, plataforma): o mesmo vídeo na mesma rede é uma pendência só.
Envio = tuple[str, str]


def _agora() -> datetime:
    """UTC sem fuso, como o banco guarda; os testes trocam este relógio."""
    return datetime.utcnow()


async def listar() -> dict:
    """As pendências vivas e as que saíram da fila, cada uma com a idade."""
    agora = _agora()
    async with AsyncSessionLocal() as db:
        candidatas = await _uma_por_envio(db)
        publicadas = await _ultima_publicacao(db, [p.alvo_id for p in candidatas])
    rotulos = await registro_do_lote.rotulos_dos_alvos(
        [(p.alvo_tipo, p.alvo_id) for p in candidatas]
    )
    em_curso = _lote_em_curso()

    vivas, fora = [], []
    for pendencia in candidatas:
        publicada_em = publicadas.get((pendencia.alvo_id, pendencia.plataforma))
        ja_saiu = publicada_em is not None and publicada_em >= pendencia.criado_em
        # Sem rótulo, o short ou o corte foi apagado: não há mais o que publicar.
        subindo = _subindo_agora(pendencia)
        if ja_saiu or subindo or pendencia.lote_id == em_curso or pendencia.alvo_id not in rotulos:
            continue
        descrita = _descrever(pendencia, rotulos[pendencia.alvo_id], agora)
        viva = descrita["situacao"] is SituacaoDaPendencia.VIVA
        (vivas if viva else fora).append(descrita)
    return {"prazo_dias": PRAZO_EM_DIAS, "vivas": vivas, "fora": fora[::-1]}


async def dispensar(pendencia_id: str) -> None:
    """O operador não vai publicar este: sai da fila, e o registro continua como está."""
    async with AsyncSessionLocal() as db, db.begin():
        (await _pendencia_parada(db, pendencia_id)).dispensada_em = _agora()


async def retomar(pendencia_id: str) -> None:
    """Volta à fila, e o prazo recomeça agora."""
    async with AsyncSessionLocal() as db, db.begin():
        pendencia = await _pendencia_parada(db, pendencia_id)
        pendencia.dispensada_em = None
        pendencia.retomada_em = _agora()


def _lote_em_curso() -> str | None:
    """O lote que a máquina ainda está subindo: quem o mostra e o cancela é o cartão dele."""
    lote = publicacao_lote.lote_atual()
    return lote.id if lote is not None and not lote.terminou else None


def _subindo_agora(pendencia: PublicacaoShort) -> bool:
    """Por API, ou pelo robô num envio avulso (RN-84)."""
    return envio_unico.esta_subindo(
        pendencia.alvo_id, pendencia.plataforma
    ) or avulso_na_fila.esta_subindo(pendencia.id)


async def _pendencia_parada(db: AsyncSession, pendencia_id: str) -> PublicacaoShort:
    """O registro, se ele ainda espera um gesto e nenhuma raia está mexendo nele."""
    pendencia = await db.get(PublicacaoShort, pendencia_id)
    if pendencia is None:
        raise NaoEncontrado("Esta publicação não está mais na fila.")
    if pendencia.estado not in ESTADOS_PENDENTES:
        raise PedidoInvalido("Esta publicação já terminou: não há o que dispensar ou retomar.")
    if _subindo_agora(pendencia):
        raise PedidoInvalido("Este vídeo está subindo agora. Espere o envio terminar.")
    if pendencia.lote_id == _lote_em_curso():
        raise PedidoInvalido("Este envio está em andamento. Espere o lote terminar ou cancele-o.")
    return pendencia


async def _uma_por_envio(db: AsyncSession) -> list[PublicacaoShort]:
    """Uma pendência por envio, na ordem em que entraram: a interrompida, ou a mais nova.

    Dois lotes com o mesmo vídeo deixam duas linhas; mostrar as duas pediria ao
    operador para resolver a mesma coisa duas vezes. A interrompida passa na frente
    (RN-67): a mais nova diria "publique de novo" de um vídeo que pode já estar no ar.
    """
    consulta = await db.scalars(
        select(PublicacaoShort)
        .where(
            PublicacaoShort.estado.in_([e.value for e in ESTADOS_PENDENTES]),
            PublicacaoShort.publicado_em.is_(None),
        )
        .order_by(PublicacaoShort.criado_em)
    )
    linhas = list(consulta)
    por_envio = {(linha.alvo_id, linha.plataforma): linha for linha in linhas}
    for linha in filter(registro_do_lote.parou_no_meio, linhas):
        if await registro_do_lote.envio_sem_desfecho(linha.alvo_id, Plataforma(linha.plataforma)):
            por_envio[(linha.alvo_id, linha.plataforma)] = linha
    return sorted(por_envio.values(), key=lambda linha: linha.criado_em)


async def _ultima_publicacao(db: AsyncSession, alvo_ids: list[str]) -> dict[Envio, datetime]:
    """Quando cada envio foi ao ar pela última vez, pelo lote ou pelo botão do corte."""
    registros = await db.execute(
        select(
            PublicacaoShort.alvo_id, PublicacaoShort.plataforma, PublicacaoShort.publicado_em
        ).where(PublicacaoShort.alvo_id.in_(alvo_ids), PublicacaoShort.publicado_em.is_not(None))
    )
    # O corte que subiu pelo botão avulso do TikTok só tem a marca no próprio corte.
    cortes = await db.execute(
        select(Corte.id, Corte.tiktok_publicado_em).where(
            Corte.id.in_(alvo_ids), Corte.tiktok_publicado_em.is_not(None)
        )
    )
    ultima: dict[Envio, datetime] = {}
    momentos = [((alvo, rede), quando) for alvo, rede, quando in registros]
    momentos += [((alvo, Plataforma.TIKTOK_HORIZONTAL.value), quando) for alvo, quando in cortes]
    for envio, quando in momentos:
        if quando is not None:
            ultima[envio] = max(quando, ultima.get(envio, quando))
    return ultima


def _descrever(pendencia: PublicacaoShort, rotulo: str, agora: datetime) -> dict:
    agendado = pendencia.agendado_para
    return {
        "id": pendencia.id,
        "lote_id": pendencia.lote_id,
        "alvo_tipo": pendencia.alvo_tipo,
        "alvo_id": pendencia.alvo_id,
        "plataforma": pendencia.plataforma,
        "plataforma_rotulo": LIMITES[Plataforma(pendencia.plataforma)].rotulo,
        "rotulo": rotulo,
        "estado": pendencia.estado,
        "detalhe": pendencia.detalhe,
        "agendado_para": (
            Agendamento(agendado.replace(tzinfo=UTC).astimezone()).legivel() if agendado else ""
        ),
        "idade_dias": idade_em_dias(pendencia.criado_em, agora),
        "retomada": pendencia.retomada_em is not None,
        "situacao": situacao_da_pendencia(
            criado_em=pendencia.criado_em,
            agora=agora,
            agendado_para=agendado,
            retomada_em=pendencia.retomada_em,
            dispensada_em=pendencia.dispensada_em,
            interrompida=registro_do_lote.parou_no_meio(pendencia),
        ),
    }
