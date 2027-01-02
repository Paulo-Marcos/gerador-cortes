"""Guardar passagens da live para um tema, vê-las, anotar e desfazer (RN-60, RN-63)."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass

from app.database import AsyncSessionLocal
from app.domain.compartilhado.erros import NaoEncontrado
from app.domain.compartilhado.url_do_youtube import id_do_video, url_canonica_do_video
from app.domain.passagem.montagem import com_titulo_da_live, itens_do_json, itens_para_json
from app.domain.passagem.passagem_guardada import (
    Intervalo,
    chave_do_tema,
    intervalo_da_passagem,
    nome_do_tema,
)
from app.domain.passagem.video_montado import recusar_se_montado
from app.domain.projeto.fala_do_intervalo import fala_do_intervalo
from app.models import Corte, Montagem, PassagemGuardada, Projeto, Tema
from app.services import videos_das_passagens
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True)
class PassagemNoTema:
    """Uma passagem guardada, como a tela do corte a mostra."""

    id: str
    tema: str
    inicio_seg: float
    fim_seg: float
    fala: str
    anotacao: str


@dataclass(frozen=True)
class PassagemComOrigem(PassagemNoTema):
    """A passagem fora do corte: precisa dizer de qual live veio, para voltar a ela."""

    tema_id: str
    url_da_live: str
    data_da_live: str
    titulo_da_live: str | None


@dataclass(frozen=True)
class ResultadoDeGuardar:
    passagem: PassagemNoTema
    ja_guardada: bool


async def listar_temas() -> list[Tema]:
    """Os temas do canal, em ordem alfabética."""
    async with AsyncSessionLocal() as db:
        return list((await db.execute(select(Tema).order_by(Tema.chave))).scalars())


async def listar_guardadas() -> list[PassagemComOrigem]:
    """Tudo o que o canal guardou, em todos os temas: a guardada por último primeiro. RN-63."""
    async with AsyncSessionLocal() as db:
        linhas = await db.execute(
            select(PassagemGuardada, Tema.nome)
            .join(Tema, Tema.id == PassagemGuardada.tema_id)
            .order_by(PassagemGuardada.criado_em.desc(), PassagemGuardada.id)
        )
        return [
            PassagemComOrigem(
                **vars(_para_a_tela(passagem, tema)),
                tema_id=passagem.tema_id,
                url_da_live=passagem.url_da_live,
                data_da_live=passagem.data_da_live,
                titulo_da_live=passagem.titulo_da_live or None,
            )
            for passagem, tema in linhas.all()
        ]


async def espaco_dos_videos_mb() -> float:
    """Quanto ocupam os vídeos que ficaram das lives limpas. RN-15."""
    async with AsyncSessionLocal() as db:
        return round(await videos_das_passagens.bytes_do_canal(db) / 1_000_000, 1)


async def listar_do_corte(corte_id: str) -> list[PassagemNoTema]:
    """As passagens da live que passam por este corte, inclusive as guardadas noutro.

    Pelo tempo, e não por um id de corte guardado: depois do Reanalisar os cortes são
    outros, e o operador ainda precisa ver o que já guardou daquele pedaço.
    """
    async with AsyncSessionLocal() as db:
        corte, projeto = await _corte_e_projeto(db, corte_id)
        if projeto.montagem is not None:
            return []  # vídeo montado: não é pedaço de live nenhuma (RN-69)
        do_corte = Intervalo(corte.inicio_seg, corte.fim_seg)
        linhas = await db.execute(
            select(PassagemGuardada, Tema.nome)
            .join(Tema, Tema.id == PassagemGuardada.tema_id)
            .where(PassagemGuardada.video_id == id_do_video(projeto.youtube_url))
            .order_by(PassagemGuardada.inicio_seg, PassagemGuardada.fim_seg, Tema.chave)
        )
        return [
            _para_a_tela(passagem, tema)
            for passagem, tema in linhas.all()
            if Intervalo(passagem.inicio_seg, passagem.fim_seg).cruza(do_corte)
        ]


async def guardar(
    corte_id: str, *, tema: str, inicio_seg: float, fim_seg: float, anotacao: str = ""
) -> ResultadoDeGuardar:
    """Guarda o intervalo no tema, que nasce aqui se ainda não existir. RN-60.

    O mesmo intervalo no mesmo tema não duplica: a anotação nova, se vier, troca a de antes.
    """
    nome, anotacao = nome_do_tema(tema), anotacao.strip()
    async with AsyncSessionLocal() as db:
        corte, projeto = await _corte_e_projeto(db, corte_id)
    recusar_se_montado(projeto.montagem)
    intervalo = intervalo_da_passagem(
        inicio_seg,
        fim_seg,
        corte=Intervalo(corte.inicio_seg, corte.fim_seg),
        duracao_da_live_seg=projeto.duracao_segundos,
    )
    copia = copiar_da_live(projeto, json.loads(projeto.transcricao_raw or "[]"), intervalo)
    o_mesmo = {campo: copia[campo] for campo in ("video_id", "inicio_seg", "fim_seg")}

    async with AsyncSessionLocal() as db, db.begin():
        # A escrita vem primeiro: dois pedidos juntos entram em fila no banco em vez de
        # os dois lerem "não existe" e gravarem duas vezes.
        await db.execute(
            insert(Tema)
            .values(id=str(uuid.uuid4()), nome=nome, chave=chave_do_tema(nome))
            .on_conflict_do_nothing(index_elements=[Tema.chave])
        )
        # Se este pedido esperou a live ser removida, já não há de onde guardar.
        await _corte_e_projeto(db, corte_id)
        do_banco = (
            await db.execute(select(Tema).where(Tema.chave == chave_do_tema(nome)))
        ).scalar_one()
        novo_id = str(uuid.uuid4())
        await db.execute(
            insert(PassagemGuardada)
            .values(
                id=novo_id,
                tema_id=do_banco.id,
                anotacao=anotacao,
                **copia,
            )
            .on_conflict_do_nothing()
        )
        passagem = (
            await db.execute(select(PassagemGuardada).filter_by(tema_id=do_banco.id, **o_mesmo))
        ).scalar_one()
        ja_guardada = passagem.id != novo_id
        if ja_guardada and anotacao:
            passagem.anotacao = anotacao
        return ResultadoDeGuardar(_para_a_tela(passagem, do_banco.nome), ja_guardada)


def copiar_da_live(projeto: Projeto, transcricao: list[dict], intervalo: Intervalo) -> dict:
    """O que a passagem leva da live, para viver sem ela. RN-60."""
    return {
        "video_id": id_do_video(projeto.youtube_url),
        "url_da_live": url_canonica_do_video(projeto.youtube_url),
        "data_da_live": projeto.data_live,
        "titulo_da_live": projeto.titulo_live or "",
        "inicio_seg": intervalo.inicio_seg,
        "fim_seg": intervalo.fim_seg,
        "fala": fala_do_intervalo(transcricao, intervalo.inicio_seg, intervalo.fim_seg),
    }


async def anotar(passagem_id: str, anotacao: str) -> None:
    """Troca a anotação da passagem; vazia, apaga a que havia. RN-63."""
    async with AsyncSessionLocal() as db, db.begin():
        passagem = await db.get(PassagemGuardada, passagem_id)
        if passagem is None:
            raise NaoEncontrado("Esta passagem já não está guardada.")
        passagem.anotacao = anotacao.strip()


async def desfazer(passagem_id: str) -> None:
    """Tira a passagem do tema. RN-60.

    Saem junto o vídeo dela e o tema que ficou sem nenhuma, se nenhuma montagem os usa.
    """
    async with AsyncSessionLocal() as db, db.begin():
        passagem = await db.get(PassagemGuardada, passagem_id)
        if passagem is None:
            raise NaoEncontrado("Esta passagem já não está guardada.")
        tema_id, pedaco = passagem.tema_id, videos_das_passagens.pedaco_de(passagem)
        await db.delete(passagem)
        await db.flush()
        await apagar_tema_sem_uso(db, tema_id)
    async with AsyncSessionLocal() as db:
        await videos_das_passagens.soltar_se_ninguem_usa(pedaco, db)


async def preencher_titulo_da_live(db: AsyncSession, video_ids: set[str], titulo: str) -> None:
    """Dá o título às cópias que não o têm, nos temas e nas montagens (RN-60, RN-66).

    Quem chama confirma a transação.
    """
    await db.execute(
        update(PassagemGuardada)
        .where(PassagemGuardada.video_id.in_(video_ids))
        .where(PassagemGuardada.titulo_da_live == "")
        .values(titulo_da_live=titulo)
    )
    for id_, texto in (await db.execute(select(Montagem.id, Montagem.itens))).all():
        antes = itens_do_json(texto)
        depois = com_titulo_da_live(antes, video_ids, titulo)
        if depois != antes:
            # A data fica: ela diz quando o operador mexeu, e aqui não foi ele.
            await db.execute(
                update(Montagem)
                .where(Montagem.id == id_)
                .values(itens=itens_para_json(depois), atualizado_em=Montagem.atualizado_em)
            )


async def apagar_tema_sem_uso(db: AsyncSession, tema_id: str) -> None:
    """O tema some quando não guarda passagem nem tem vídeo em montagem. RN-60, RN-66."""
    await db.execute(
        delete(Tema).where(
            Tema.id == tema_id,
            ~select(PassagemGuardada.id).where(PassagemGuardada.tema_id == tema_id).exists(),
            ~select(Montagem.tema_id).where(Montagem.tema_id == tema_id).exists(),
        )
    )


async def _corte_e_projeto(db: AsyncSession, corte_id: str) -> tuple[Corte, Projeto]:
    linha = (
        await db.execute(
            select(Corte, Projeto)
            .join(Projeto, Projeto.id == Corte.projeto_id)
            .where(Corte.id == corte_id)
        )
    ).first()
    if linha is None:
        raise NaoEncontrado("Corte não encontrado")
    return linha.Corte, linha.Projeto


def _para_a_tela(passagem: PassagemGuardada, tema: str) -> PassagemNoTema:
    return PassagemNoTema(
        id=passagem.id,
        tema=tema,
        inicio_seg=passagem.inicio_seg,
        fim_seg=passagem.fim_seg,
        fala=passagem.fala,
        anotacao=passagem.anotacao,
    )
