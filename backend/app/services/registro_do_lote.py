"""O que o lote de publicação LÊ do banco (D-564, D-799), e o "publiquei" que grava.

Saiu do `publicacao_lote` quando ele chegou ao teto de tamanho que o CI confere
(D-771): lá ficou o que o lote FAZ — raias, estados, vigília —, aqui o que ele
consulta para decidir. São leituras sobre `PublicacaoShort`, `Short` e `Corte`
(e a fila do YouTube longo, que a agenda dos horizontais lê, D-934), mais a
gravação da confirmação à mão (D-894) e a linha do envio por API (RN-67), sem estado em memória.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import NamedTuple

from app.database import AsyncSessionLocal
from app.domain.publicacao.agendamento import instante_do_youtube
from app.domain.publicacao.publicacao import ModoPublicacao, Plataforma
from app.domain.publicacao.ritmo_publicacao import (
    ESTADOS_DO_OPERADOR,
    EstadoItem,
    publicados_no_dia,
)
from app.models import Corte, PublicacaoShort, YoutubeVideoStat
from app.services.itens_do_lote import JA_PUBLICADO, ItemDoLote, Lote
from sqlalchemy import func, or_, select

ALVO_SHORT = "short"
ALVO_CORTE = "corte"
CONFIRMADO_A_MAO = "voce marcou como publicado"


async def gravar_itens(lote: Lote) -> None:
    """A linha de cada item, no estado em que ele entrou no lote."""
    async with AsyncSessionLocal() as db, db.begin():
        db.add_all(
            PublicacaoShort(
                id=item.registro_id,
                alvo_tipo=item.alvo_tipo,
                alvo_id=item.alvo_id,
                plataforma=item.plataforma.value,
                estado=item.estado.value,
                lote_id=lote.id,
                detalhe=item.detalhe,
                agendado_para=item.agendado_para_utc(),
            )
            for item in lote.itens
        )


async def ja_publicados(alvo_ids: list[str]) -> dict[str, set[str]]:
    """Por alvo, as plataformas onde ele JÁ foi publicado de verdade.

    Só conta `publicado_em` preenchido: um pacote manual montado não é uma
    publicação, e tratá-lo como tal esconderia do operador o que falta subir.
    """
    if not alvo_ids:
        return {}

    async with AsyncSessionLocal() as db:
        linhas = (
            await db.execute(
                select(PublicacaoShort).where(
                    PublicacaoShort.alvo_id.in_(alvo_ids),
                    PublicacaoShort.publicado_em.is_not(None),
                )
            )
        ).scalars()

        mapa: dict[str, set[str]] = {}
        for linha in linhas:
            mapa.setdefault(linha.alvo_id, set()).add(linha.plataforma)
        return mapa


async def ja_saiu(item: ItemDoLote) -> bool:
    """Este vídeo já está nesta plataforma, mesmo que tenha ido por fora do lote?"""
    return item.plataforma.value in (await ja_publicados([item.alvo_id])).get(item.alvo_id, set())


async def publicados_hoje(plataforma: Plataforma) -> int:
    """Quantos já saíram hoje nesta plataforma — o que a cota do YouTube gasta."""
    async with AsyncSessionLocal() as db:
        linhas = (
            await db.execute(
                select(PublicacaoShort.publicado_em).where(
                    PublicacaoShort.plataforma == plataforma.value,
                    PublicacaoShort.publicado_em.is_not(None),
                )
            )
        ).scalars()
        return publicados_no_dia([m for m in linhas if m], datetime.utcnow())


# Estados que NÃO seguram a vaga: o item saiu da fila sem ir ao ar.
ESTADOS_SEM_VAGA = (EstadoItem.CANCELADO.value, EstadoItem.ERRO.value, EstadoItem.PULADO.value)


async def ultimo_agendado(plataformas: list[str]) -> datetime | None:
    """O instante mais tarde já marcado ou publicado nestas plataformas (D-908).

    É o ponto de partida do próximo lote: continuar depois dele é o que faz dois
    lotes seguidos preencherem os dias em vez de se empilharem no mesmo bloco.
    Item cancelado, com erro, pulado ou dispensado (RN-54) não segura a vaga, mas o
    publicado segura, ainda que alguém o tenha dispensado antes. Devolve ciente do
    fuso local, como o escalonamento espera; o banco guarda UTC sem fuso.
    """
    async with AsyncSessionLocal() as db:
        linhas = (
            await db.execute(
                select(PublicacaoShort.agendado_para, PublicacaoShort.publicado_em).where(
                    PublicacaoShort.plataforma.in_(plataformas),
                    PublicacaoShort.estado.not_in(ESTADOS_SEM_VAGA),
                    or_(
                        PublicacaoShort.dispensada_em.is_(None),
                        PublicacaoShort.estado == EstadoItem.PUBLICADO.value,
                    ),
                )
            )
        ).all()
    instantes = [m for agendado, publicado in linhas for m in (agendado, publicado) if m]
    if not instantes:
        return None
    return max(instantes).replace(tzinfo=UTC).astimezone()


async def ultimo_no_youtube() -> datetime | None:
    """O corte agendado ou publicado mais tarde no YouTube longo (D-934).

    É a partida do próximo lote de cortes, como `ultimo_agendado` é a dos
    shorts. Vem de dois lugares porque o upload grava a data só quando agenda:
    o corte que subiu na hora só tem data na sincronização do canal. Vídeo do
    canal sem corte local (um Short, uma live) não é desta fila.
    """
    async with AsyncSessionLocal() as db:
        agendados = (
            await db.execute(
                select(Corte.youtube_scheduled_at).where(Corte.youtube_scheduled_at != "")
            )
        ).scalars()
        instantes = [m for m in map(instante_do_youtube, agendados) if m]
        publicados = (
            await db.execute(
                select(YoutubeVideoStat.publicado_em).where(
                    YoutubeVideoStat.corte_id.is_not(None),
                    YoutubeVideoStat.publicado_em.is_not(None),
                )
            )
        ).scalars()
        instantes += [m.replace(tzinfo=UTC) for m in publicados if m]
    return max(instantes).astimezone() if instantes else None


async def rotulos_dos_alvos(alvos: list[tuple[str, str]]) -> dict[str, str]:
    """O título de cada alvo, para a tela falar de vídeos e não de uuids."""
    from app.models import Corte, Short

    ids_short = [a for t, a in alvos if t == ALVO_SHORT]
    ids_corte = [a for t, a in alvos if t == ALVO_CORTE]
    rotulos: dict[str, str] = {}

    async with AsyncSessionLocal() as db:
        if ids_short:
            for short in (await db.execute(select(Short).where(Short.id.in_(ids_short)))).scalars():
                rotulos[short.id] = short.titulo_sugerido or f"Short {short.numero}"
        if ids_corte:
            for corte in (await db.execute(select(Corte).where(Corte.id.in_(ids_corte)))).scalars():
                rotulos[corte.id] = corte.titulo_proposto or f"Corte {corte.numero}"
    return rotulos


async def historico_do_corte(corte_id: str) -> list[dict]:
    """O que já foi publicado dos shorts DESTE corte — e do próprio corte.

    A tela de seleção usa isto para nascer sabendo: o operador vê de cara o que
    falta, em vez de descobrir na hora em que o lote pula metade dos itens.
    """
    from app.models import Short

    async with AsyncSessionLocal() as db:
        ids = [
            s.id
            for s in (await db.execute(select(Short).where(Short.corte_id == corte_id))).scalars()
        ]
        ids.append(corte_id)

        linhas = (
            await db.execute(
                select(PublicacaoShort)
                .where(PublicacaoShort.alvo_id.in_(ids))
                .order_by(PublicacaoShort.criado_em.desc())
            )
        ).scalars()

        return [
            {
                "alvo_id": linha.alvo_id,
                "plataforma": linha.plataforma,
                "estado": linha.estado,
                "url": linha.url,
                "detalhe": linha.detalhe,
                "publicado_em": linha.publicado_em.isoformat() if linha.publicado_em else "",
            }
            for linha in linhas
        ]


# RN-67: o envio começou, e ninguém disse como acabou.
_SEM_DESFECHO = (EstadoItem.PREPARANDO.value, EstadoItem.CONFERIR.value)


def parou_no_meio(registro: PublicacaoShort) -> bool:
    """A linha é de um envio por API sem desfecho; o robô tem a vigília dele."""
    return registro.modo == ModoPublicacao.API.value and registro.estado in _SEM_DESFECHO


async def envio_sem_desfecho(alvo_id: str, plataforma: Plataforma) -> bool:
    """Há um envio por API deste vídeo que parou no meio e espera o operador?

    Publicar ou dispensar depois resolve tudo o que parou antes: a Fila mostra uma linha
    por vídeo (RN-54), e a que ficasse atrás o prenderia sem ninguém ver.
    """
    deste_video = (
        PublicacaoShort.alvo_id == alvo_id,
        PublicacaoShort.plataforma == plataforma.value,
    )
    async with AsyncSessionLocal() as db:
        gestos = await db.execute(
            select(
                func.max(PublicacaoShort.publicado_em), func.max(PublicacaoShort.dispensada_em)
            ).where(*deste_video)
        )
        parado_em = await db.scalar(
            select(func.max(PublicacaoShort.criado_em)).where(
                *deste_video,
                PublicacaoShort.modo == ModoPublicacao.API.value,
                PublicacaoShort.estado.in_(_SEM_DESFECHO),
            )
        )
        resolvido_em = max((g for g in gestos.one() if g), default=None)
    return parado_em is not None and (resolvido_em is None or resolvido_em < parado_em)


async def abrir(
    registro_id: str, alvo_tipo: str, alvo_id: str, plataforma: Plataforma, modo: str
) -> bool:
    """Garante a linha deste envio antes de ele subir. Diz se ela nasceu aqui (o avulso)."""
    async with AsyncSessionLocal() as db:
        registro = await db.get(PublicacaoShort, registro_id)
        nasce = registro is None
        if registro is None:
            registro = PublicacaoShort(
                id=registro_id, alvo_tipo=alvo_tipo, alvo_id=alvo_id, plataforma=plataforma.value
            )
            db.add(registro)
        registro.estado = EstadoItem.PREPARANDO.value
        registro.modo = modo
        # O que conta é quando o envio começou: o gesto feito enquanto o item esperava na raia
        # não é sobre ele, e o esconderia da Fila se parasse no meio.
        registro.criado_em = datetime.utcnow()
        await db.commit()
        return nasce


async def pedir_conferencia(registro_id: str, motivo: str) -> None:
    async with AsyncSessionLocal() as db:
        registro = await db.get(PublicacaoShort, registro_id)
        # O "publiquei" dado durante o envio é do operador: a falha não o desfaz.
        if registro is not None and registro.publicado_em is None:
            registro.estado, registro.detalhe = EstadoItem.CONFERIR.value, motivo
            await db.commit()


async def apagar(registro_id: str) -> None:
    async with AsyncSessionLocal() as db:
        registro = await db.get(PublicacaoShort, registro_id)
        if registro is not None and registro.publicado_em is None:
            await db.delete(registro)
            await db.commit()


async def gravar_no_ar(
    registro_id: str, alvo_tipo: str, alvo_id: str, plataforma: Plataforma, modo: str, url: str
) -> None:
    """O vídeo subiu: a linha DESTE envio guarda o link, antes da capa (RN-51).

    Pode repetir: a linha é a mesma, e a cota conta um envio só. Sem lote, ela nasce aqui.
    """
    async with AsyncSessionLocal() as db:
        registro = await db.get(PublicacaoShort, registro_id)
        if registro is None:
            registro = PublicacaoShort(
                id=registro_id, alvo_tipo=alvo_tipo, alvo_id=alvo_id, plataforma=plataforma.value
            )
            db.add(registro)
        registro.estado = EstadoItem.PUBLICADO.value
        registro.modo = modo
        registro.url = url
        registro.publicado_em = registro.publicado_em or datetime.utcnow()
        await db.commit()


class Confirmacao(NamedTuple):
    """O envio de que o "publiquei" falou. `tipo` é `None` se ele já estava publicado."""

    registro_id: str
    tipo: str | None


def _o_deste_clique(registros: list[PublicacaoShort], lote_em_curso: str) -> PublicacaoShort | None:
    """De qual envio o "publiquei" fala, do mais novo para o mais antigo.

    O que falhou só vale se começou depois da última publicação (o "Republicar" que o
    operador terminou à mão): o de antes dela, reaberto, contaria dois posts para um vídeo.
    O que espera a vez no lote em curso só vale se não houver outro: o "Republicar" na fila é
    outro post. O de um lote que o reinício do app interrompeu não sobe mais, e é pendência (RN-54).
    """

    def parado(r: PublicacaoShort) -> bool:
        na_fila = r.estado == EstadoItem.AGUARDANDO.value and r.lote_id == lote_em_curso
        return na_fila or r.estado in ESTADOS_SEM_VAGA

    # O "publiquei" dado durante o envio deixa a data mesmo se o robô falhar depois.
    no_ar = next((r for r in registros if r.publicado_em or not parado(r)), None)
    if no_ar is not None and no_ar.publicado_em is None:
        return no_ar
    saiu_em = max((r.publicado_em for r in registros if r.publicado_em), default=None)
    if saiu_em is None:
        return min(registros, key=lambda r: r.estado in ESTADOS_SEM_VAGA, default=None)
    falhou = (
        r
        for r in registros
        if r.publicado_em is None
        and r.criado_em > saiu_em
        and r.estado in (EstadoItem.ERRO.value, EstadoItem.CANCELADO.value)
    )
    return next(falhou, no_ar)


async def gravar_confirmacao(
    alvo_id: str, plataforma: Plataforma, alvo_tipo: str, url: str, lote_em_curso: str = ""
) -> Confirmacao:
    """Grava o "publiquei" de `publicacao_lote.confirmar` e diz qual envio ele fechou."""
    async with AsyncSessionLocal() as db:
        registro = _o_deste_clique(
            list(
                await db.scalars(
                    select(PublicacaoShort)
                    .where(
                        PublicacaoShort.alvo_id == alvo_id,
                        PublicacaoShort.plataforma == plataforma.value,
                    )
                    .order_by(PublicacaoShort.criado_em.desc())
                )
            ),
            lote_em_curso,
        )
        if registro is not None and registro.publicado_em is not None:
            if url and not registro.url:
                registro.url = url
                await db.commit()
            return Confirmacao(registro.id, None)
        if registro is None:
            registro = PublicacaoShort(
                id=str(uuid.uuid4()),
                alvo_tipo=alvo_tipo,
                alvo_id=alvo_id,
                plataforma=plataforma.value,
            )
            db.add(registro)
        registro.estado = EstadoItem.PUBLICADO.value
        registro.detalhe = CONFIRMADO_A_MAO
        if url:
            registro.url = url
        registro.publicado_em = datetime.utcnow()
        await db.commit()
    # O tipo gravado no lote manda: o "publiquei" do painel chega sem ele.
    return Confirmacao(registro.id, registro.alvo_tipo or alvo_tipo)


async def acertar_o_item(item: ItemDoLote, fechado: str, *, republicar: bool) -> None:
    """Põe o cartão do lote em dia depois do "publiquei", e solta a vigília da aba (D-591).

    Publicado, se o clique fechou o envio dele (`fechado`). Se o vídeo saiu por outro envio,
    `PULADO`: o post já foi contado lá, e a linha deste larga a vaga. Não muda o que está
    subindo, nem o "Republicar" que espera a vez: são outro post.
    """
    async with AsyncSessionLocal() as db:
        registro = await db.get(PublicacaoShort, item.registro_id)
        encerra = {*ESTADOS_DO_OPERADOR, EstadoItem.ERRO, EstadoItem.CANCELADO}
        if not republicar:
            encerra.add(EstadoItem.AGUARDANDO)
        if registro is None or item.estado is EstadoItem.PUBLICADO:
            return
        if item.registro_id == fechado or registro.publicado_em is not None:
            item.estado, item.detalhe = EstadoItem.PUBLICADO, CONFIRMADO_A_MAO
        elif item.estado in encerra:
            item.estado, item.detalhe = EstadoItem.PULADO, JA_PUBLICADO
        else:
            return
        item.espera.set()
        registro.estado, registro.detalhe = item.estado.value, item.detalhe
        await db.commit()
