"""Gerar o vídeo do roteiro de uma montagem, como projeto novo (RN-69).

O projeto nasce com o vídeo, a legenda e um corte aprovado que vai do começo ao fim. Daí em
diante é um projeto como os outros: bruto, cenas, capa, render e publicação não sabem de
onde ele veio.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import shutil
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from app.core.channel_paths import para_relativo_ao_projeto, projetos_dir, resolver_do_projeto
from app.core.logging import operational_error, operational_info
from app.database import AsyncSessionLocal
from app.domain.compartilhado.erros import NaoEncontrado, PedidoInvalido
from app.domain.compartilhado.time_convert import seg_to_hms
from app.domain.passagem.montagem import ItemDaMontagem
from app.domain.passagem.video_montado import VideoMontado
from app.infrastructure import emenda_das_passagens
from app.models import Corte, Projeto, StatusCorte, StatusProjeto, Tema
from app.services import materia_da_montagem as materia
from app.services import montagens, progresso_do_projeto, videos_das_passagens
from app.services.ciclo_de_vida import mudar_projeto
from app.services.corte import CorteService
from app.services.progresso_do_projeto import CanalDeProgresso
from app.services.render.remotion_render import vaga_de_render
from app.services.tasks import fire_and_forget
from app.services.transcricao_interrompida import concluir_apesar_de_cancelar
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

_INTERROMPIDA = "A montagem do vídeo foi interrompida antes do fim. Use 'Reiniciar'."
_EM_ANDAMENTO = (StatusProjeto.PENDENTE, StatusProjeto.BAIXANDO, StatusProjeto.TRANSCREVENDO)


@dataclass(frozen=True)
class VideoPedido:
    projeto_id: str
    # O mesmo roteiro já tinha o seu projeto: nada foi criado.
    ja_existia: bool


async def gerar(tema_id: str) -> VideoPedido:
    """Cria o projeto do roteiro de agora e começa a montar em segundo plano.

    O mesmo roteiro dá sempre o mesmo projeto. Se a montagem dele falhou, ou se o vídeo já
    foi limpo do disco, ela recomeça.
    """
    itens = (await montagens.ler(tema_id)).itens
    if not itens:
        raise PedidoInvalido("O roteiro está vazio: escolha as passagens antes de gerar o vídeo.")
    async with AsyncSessionLocal() as db:
        pronto = await _projeto_do_roteiro(db, tema_id, itens)
        if pronto and not _falta_montar(pronto):
            return VideoPedido(pronto.id, ja_existia=True)
    # Antes de criar: sem o vídeo de uma passagem, não nasce um projeto que não termina.
    lives = await materia.lives_no_app(itens)
    await materia.achar_videos(itens, lives)
    layout = await materia.layout_em_comum(lives)

    async with AsyncSessionLocal() as db, db.begin():
        # Uma escrita que não muda nada, antes de ler: o clique duplo entra em fila no banco,
        # e o segundo já encontra o projeto do primeiro.
        nome = await db.scalar(
            update(Tema).where(Tema.id == tema_id).values(chave=Tema.chave).returning(Tema.nome)
        )
        if nome is None:
            raise NaoEncontrado("Este tema já não existe.")
        projeto = await _projeto_do_roteiro(db, tema_id, itens)
        ja_existia = projeto is not None
        if projeto is None:
            projeto = _novo_projeto(VideoMontado(tema_id, nome, list(itens)), layout)
            db.add(projeto)
        elif not _falta_montar(projeto):
            return VideoPedido(projeto.id, ja_existia=True)
        else:
            _voltar_ao_comeco(projeto)
        pedido = VideoPedido(projeto.id, ja_existia)
    _montar_em_segundo_plano(pedido.projeto_id)
    return pedido


async def _projeto_do_roteiro(
    db: AsyncSession, tema_id: str, itens: Sequence[ItemDaMontagem]
) -> Projeto | None:
    montados = await db.scalars(
        select(Projeto).where(Projeto.montagem.is_not(None)).order_by(Projeto.criado_em.desc())
    )
    return next((p for p in montados if _montado(p).e_de(tema_id, itens)), None)


def _montado(projeto: Projeto) -> VideoMontado:
    return VideoMontado.do_json(projeto.montagem or "")


def _falta_montar(projeto: Projeto) -> bool:
    if projeto.status in _EM_ANDAMENTO:
        return False
    if projeto.status == StatusProjeto.ERRO or not projeto.arquivo_video_path:
        return True
    return not resolver_do_projeto(projeto.arquivo_video_path, projeto.id).is_file()


def _novo_projeto(montado: VideoMontado, layout: str) -> Projeto:
    return Projeto(
        id=str(uuid.uuid4()),
        # Não há live: o endereço vazio é o que as telas já sabem ler como "sem live".
        youtube_url="",
        titulo_live=montado.tema,
        # Para cima: a borda do corte não pode passar do fim do vídeo.
        duracao_segundos=math.ceil(montado.duracao_seg),
        layout_youtube_padrao=layout,
        montagem=montado.para_json(),
    )


def _voltar_ao_comeco(projeto: Projeto) -> None:
    mudar_projeto(projeto, StatusProjeto.PENDENTE, origem="montagem")
    projeto.erro_msg = ""


async def recomecar(projeto_id: str) -> None:
    """Monta de novo o projeto cuja montagem falhou; se outro pedido já o fez, nada. RN-69."""
    async with AsyncSessionLocal() as db, db.begin():
        # Como no `gerar`: escreve antes de ler, para os pedidos juntos entrarem em fila.
        await db.execute(
            update(Projeto).where(Projeto.id == projeto_id).values(montagem=Projeto.montagem)
        )
        projeto = await db.get_one(Projeto, projeto_id)
        if not _falta_montar(projeto):
            return
        _voltar_ao_comeco(projeto)
        # A pasta do vídeo parte do id que o banco devolveu, nunca do que veio na URL.
        id_do_banco = projeto.id
    _montar_em_segundo_plano(id_do_banco)


async def destravar_interrompidas() -> int:
    """No boot: a montagem que o reinício cortou vai para `erro`, onde se reinicia."""
    async with AsyncSessionLocal() as db, db.begin():
        presos = (
            await db.scalars(
                select(Projeto).where(
                    Projeto.montagem.is_not(None), Projeto.status.in_(_EM_ANDAMENTO)
                )
            )
        ).all()
        for projeto in presos:
            mudar_projeto(projeto, StatusProjeto.ERRO, origem="boot")
            projeto.erro_msg = _INTERROMPIDA
    return len(presos)


def _montar_em_segundo_plano(projeto_id: str) -> None:
    fire_and_forget(_montar(projeto_id), name=f"montagem-{projeto_id[:8]}")


async def _montar(projeto_id: str) -> None:
    canal = progresso_do_projeto.abrir(projeto_id)
    try:
        video = await _fazer_o_video(projeto_id, canal)
        await _transcrever(projeto_id, video, canal)
        await _concluir(projeto_id)
        canal.put_nowait({"status": "pronto", "progresso": 100})
        operational_info("MONTAGEM", f"vídeo {projeto_id[:8]} montado")
    except asyncio.CancelledError:
        await concluir_apesar_de_cancelar(_falhar(projeto_id, _INTERROMPIDA, canal))
        raise
    except Exception as exc:  # noqa: BLE001 — tarefa de fundo: a falha vai para a tela
        logger.exception("[Montagem] vídeo %s falhou", projeto_id[:8])
        operational_error("MONTAGEM", f"vídeo {projeto_id[:8]} falhou: {exc}")
        await _falhar(projeto_id, str(exc), canal)
    finally:
        progresso_do_projeto.fechar(projeto_id, canal)


async def _fazer_o_video(projeto_id: str, canal: CanalDeProgresso) -> Path:
    def avancar(parte: float, mensagem: str = "Montando o vídeo") -> None:
        canal.put_nowait(
            {"status": "baixando", "progresso": round(100 * parte, 1), "mensagem": mensagem}
        )

    # A mesma vaga dos renders: dois trabalhos pesados não disputam a máquina.
    async with vaga_de_render(lambda motivo: avancar(0, motivo)):
        montado = await _mudar_status(projeto_id, StatusProjeto.BAIXANDO)
        lives = await materia.lives_no_app(montado.itens)
        videos = await materia.achar_videos(montado.itens, lives)
        avancar(0, "Conferindo a sincronia da webcam nas lives")
        medidas = await materia.medir_a_webcam(montado.itens, lives)
        pedacos = materia.pedacos_da_emenda(montado.itens, videos, medidas)
        # Medir leva minutos: o projeto removido nesse meio-tempo não começa a ser montado.
        async with AsyncSessionLocal() as db:
            await _exigir(db, projeto_id)
        destino = projetos_dir() / projeto_id / "video.mkv"
        try:
            await emenda_das_passagens.emendar(pedacos, destino, avancar)
        except emenda_das_passagens.PassagemIlegivel as erro:
            qual = materia.descrever(montado.itens[erro.posicao])
            raise RuntimeError(f"Não deu para ler a passagem {qual}: {erro}") from erro

    sem_correcao = [
        i.passagem_id for i, medida in zip(montado.itens, medidas, strict=True) if medida is None
    ]
    async with AsyncSessionLocal() as db, db.begin():
        projeto = await _exigir(db, projeto_id)
        projeto.arquivo_video_path = para_relativo_ao_projeto(destino, projeto_id)
        projeto.arquivos_limpos = False
        projeto.progresso_download = 100
        projeto.montagem = replace(montado, sem_correcao=sem_correcao).para_json()
    return destino


async def _transcrever(projeto_id: str, video: Path, canal: CanalDeProgresso) -> None:
    montado = await _mudar_status(projeto_id, StatusProjeto.TRANSCREVENDO)
    async with AsyncSessionLocal() as db:
        if (await _exigir(db, projeto_id)).transcricao_raw:
            return  # o vídeo é o mesmo, e o operador pode ter corrigido a fala
    lives = await materia.lives_no_app(montado.itens)
    legenda = await materia.obter_legenda(montado, lives, video, canal)
    async with AsyncSessionLocal() as db, db.begin():
        projeto = await _exigir(db, projeto_id)
        projeto.transcricao_raw = json.dumps(legenda, ensure_ascii=False)


async def _concluir(projeto_id: str) -> None:
    """Com o corte pronto antes do status: `pronto` sem corte ofereceria analisar o vídeo."""
    async with AsyncSessionLocal() as db, db.begin():
        projeto = await _exigir(db, projeto_id)
        tem_corte = await db.scalar(
            select(func.count(Corte.id)).where(Corte.projeto_id == projeto_id)
        )
        if not tem_corte:
            montado = _montado(projeto)
            db.add(
                Corte(
                    id=str(uuid.uuid4()),
                    projeto_id=projeto_id,
                    numero=1,
                    titulo_proposto=montado.tema,
                    inicio_hms=seg_to_hms(0),
                    fim_hms=seg_to_hms(montado.duracao_seg),
                    inicio_seg=0.0,
                    fim_seg=montado.duracao_seg,
                    # As passagens já foram escolhidas uma a uma: não há proposta a julgar.
                    status=StatusCorte.APROVADO,
                )
            )
    async with AsyncSessionLocal() as db:
        await CorteService.sincronizar_transcricao_do_projeto(projeto_id, db)
    montado = await _mudar_status(projeto_id, StatusProjeto.PRONTO)
    async with AsyncSessionLocal() as db:
        await videos_das_passagens.soltar_as_do_video(montado.para_json(), db)


async def _mudar_status(projeto_id: str, status: StatusProjeto) -> VideoMontado:
    async with AsyncSessionLocal() as db, db.begin():
        projeto = await _exigir(db, projeto_id)
        mudar_projeto(projeto, status, origem="montagem")
        return _montado(projeto)


async def _exigir(db: AsyncSession, projeto_id: str) -> Projeto:
    projeto = await db.get(Projeto, projeto_id)
    if projeto is None:
        raise NaoEncontrado("O projeto foi removido enquanto o vídeo era montado.")
    return projeto


async def _falhar(projeto_id: str, motivo: str, canal: CanalDeProgresso) -> None:
    async with AsyncSessionLocal() as db, db.begin():
        projeto = await db.get(Projeto, projeto_id)
        if projeto is not None:
            mudar_projeto(projeto, StatusProjeto.ERRO, origem="montagem")
            projeto.erro_msg = motivo
    if projeto is None:
        # Removido no meio: o que a montagem gravou depois disso não é de ninguém.
        pasta = projetos_dir() / projeto_id
        await asyncio.to_thread(shutil.rmtree, pasta, ignore_errors=True)
    # Depois do status: ao receber o aviso, a tela relê o projeto.
    canal.put_nowait({"status": "erro", "mensagem": motivo})
