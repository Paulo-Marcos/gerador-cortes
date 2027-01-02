"""Montar um vídeo com as passagens de um tema: ler, listar e gravar o roteiro (RN-66)."""

from __future__ import annotations

import json
import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from app.core.channel_paths import projetos_dir
from app.database import AsyncSessionLocal
from app.domain.compartilhado.erros import NaoEncontrado, PedidoInvalido
from app.domain.compartilhado.url_do_youtube import id_do_video
from app.domain.passagem.montagem import (
    Escolha,
    ItemDaMontagem,
    itens_do_json,
    itens_para_json,
    montar_itens,
)
from app.domain.passagem.video_montado import VideoMontado
from app.infrastructure.emenda_das_passagens import conferir_espaco
from app.models import Montagem, PassagemGuardada, Projeto, Tema
from app.services import passagens
from app.services.layout_do_video_montado import layout_do_video
from app.services.projeto import ProjetoService
from app.services.projeto_do_roteiro import VideoDoTema, video_do_tema
from app.services.videos_das_passagens import PedacoDaLive, pedaco_de, soltar_se_ninguem_usa
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True)
class MontagemDoTema:
    tema_id: str
    tema: str
    itens: list[ItemDaMontagem]
    # Das passagens do tema e das da montagem, as que hoje não têm vídeo no disco.
    sem_video: list[str]
    # O vídeo já gerado, se algum (RN-69).
    video: VideoDoTema | None
    # Ids das passagens de live com recorte de imagem diferente do que o vídeo recebe.
    outro_layout: list[str]
    # Quantos bytes a montagem pede livres no disco, e se hoje faltam.
    espaco_preciso: int
    falta_espaco: bool


@dataclass(frozen=True)
class MontagemComecada:
    tema_id: str
    tema: str
    passagem_ids: list[str]


async def listar() -> list[MontagemComecada]:
    """Os vídeos começados, o mexido por último primeiro."""
    async with AsyncSessionLocal() as db:
        linhas = await db.execute(
            select(Montagem, Tema.nome)
            .join(Tema, Tema.id == Montagem.tema_id)
            .order_by(Montagem.atualizado_em.desc(), Tema.chave)
        )
        return [
            MontagemComecada(
                montagem.tema_id, nome, [i.passagem_id for i in itens_do_json(montagem.itens)]
            )
            for montagem, nome in linhas.all()
        ]


async def ler(tema_id: str) -> MontagemDoTema:
    """A montagem do tema; sem itens se ela ainda não começou."""
    async with AsyncSessionLocal() as db:
        tema = await db.get(Tema, tema_id)
        if tema is None:
            raise NaoEncontrado("Este tema já não existe.")
        itens = _itens(await _montagem(db, tema_id))
        return await _para_a_tela(db, tema, itens, await _do_tema(db, tema_id))


async def gravar(tema_id: str, escolhas: Sequence[Escolha]) -> MontagemDoTema:
    """Troca o roteiro pelo que veio; sem nenhuma passagem, a montagem deixa de existir.

    O vídeo de uma passagem que saiu daqui só fica no disco se o tema ainda a guarda.
    """
    async with AsyncSessionLocal() as db, db.begin():
        # Uma escrita que não muda nada, antes de ler: põe na fila do banco a outra gravação
        # do mesmo tema, que senão criaria uma segunda montagem, e quem estiver tirando do
        # tema, agora, a passagem que esta vai copiar.
        achado = await db.execute(
            update(Tema).where(Tema.id == tema_id).values(chave=Tema.chave).returning(Tema.id)
        )
        if achado.scalar_one_or_none() is None:
            raise NaoEncontrado("Este tema já não existe.")
        tema = await db.get_one(Tema, tema_id)
        montagem = await _montagem(db, tema_id)
        antes, do_tema = _itens(montagem), await _do_tema(db, tema_id)
        # A cópia que já está na montagem vale sobre a do tema.
        itens = montar_itens(escolhas, {i.passagem_id: i for i in [*do_tema, *antes]})
        if itens and montagem is None:
            db.add(Montagem(id=str(uuid.uuid4()), tema_id=tema_id, itens=itens_para_json(itens)))
        elif itens and montagem is not None:
            montagem.itens = itens_para_json(itens)
        elif montagem is not None:
            await db.delete(montagem)
        await db.flush()
        await passagens.apagar_tema_sem_uso(db, tema_id)

    async with AsyncSessionLocal() as db:
        ficaram = {i.pedaco for i in itens}
        for saiu in (i for i in antes if i.pedaco not in ficaram):
            await soltar_se_ninguem_usa(pedaco_de(saiu), db)
        return await _para_a_tela(db, tema, itens, do_tema)


async def roteiro_de_agora(db: AsyncSession, tema_id: str) -> list[ItemDaMontagem]:
    """Os itens da montagem do tema; vazio se ela não existe mais."""
    return _itens(await _montagem(db, tema_id))


async def _montagem(db: AsyncSession, tema_id: str) -> Montagem | None:
    return await db.scalar(
        select(Montagem)
        .where(Montagem.tema_id == tema_id)
        .order_by(Montagem.atualizado_em.desc(), Montagem.id)
        .limit(1)
    )


def _itens(montagem: Montagem | None) -> list[ItemDaMontagem]:
    return itens_do_json(montagem.itens) if montagem else []


async def _do_tema(db: AsyncSession, tema_id: str) -> list[ItemDaMontagem]:
    guardadas = await db.scalars(
        select(PassagemGuardada).where(PassagemGuardada.tema_id == tema_id)
    )
    return [item_da_passagem(p) for p in guardadas]


def item_da_passagem(p: PassagemGuardada) -> ItemDaMontagem:
    """A cópia da passagem que entra na montagem. RN-66."""
    return ItemDaMontagem(
        passagem_id=p.id,
        video_id=p.video_id,
        url_da_live=p.url_da_live,
        titulo_da_live=p.titulo_da_live,
        data_da_live=p.data_da_live,
        inicio_seg=p.inicio_seg,
        fim_seg=p.fim_seg,
        fala=p.fala,
        sincronia=json.loads(p.sincronia) if p.sincronia else None,
    )


async def _para_a_tela(
    db: AsyncSession, tema: Tema, itens: list[ItemDaMontagem], do_tema: list[ItemDaMontagem]
) -> MontagemDoTema:
    por_id = {i.passagem_id: pedaco_de(i) for i in [*do_tema, *itens]}
    ausentes = await _sem_video(set(por_id.values()), db)
    espaco = conferir_espaco(projetos_dir(), VideoMontado(tema.id, tema.nome, itens).duracao_seg)
    return MontagemDoTema(
        tema_id=tema.id,
        tema=tema.nome,
        itens=itens,
        sem_video=[id_ for id_, pedaco in por_id.items() if pedaco in ausentes],
        video=await video_do_tema(db, tema.id, itens),
        outro_layout=(await layout_do_video(db, itens)).destoam,
        espaco_preciso=espaco.preciso,
        falta_espaco=espaco.livre < espaco.preciso,
    )


async def _sem_video(pedacos: set[PedacoDaLive], db: AsyncSession) -> set[PedacoDaLive]:
    """Os que não têm nem o arquivo próprio nem a live baixada: não há de onde montar."""
    faltam = {p for p in pedacos if not p.arquivo.is_file()}
    if not faltam:
        return set()
    na_live: set[str] = set()
    for projeto_id, url in (await db.execute(select(Projeto.id, Projeto.youtube_url))).all():
        try:
            video_id = id_do_video(url)
        except PedidoInvalido:
            continue  # sem o id do vídeo, nada pôde ser guardado desta live
        if any(p.video_id == video_id for p in faltam) and (
            await ProjetoService.obter_video_proxy_path(projeto_id, db)
        ):
            na_live.add(video_id)
    return {p for p in faltam if p.video_id not in na_live}
