"""RN-93: o que a tela da live mostra do resumo, e o pedido para montá-lo."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.core import channel_paths
from app.core.tarefas_ativas import NOME_DO_RESUMO
from app.database import AsyncSessionLocal
from app.domain.compartilhado.erros import NaoEncontrado, PedidoInvalido
from app.domain.compartilhado.url_do_youtube import id_do_video
from app.domain.passagem.montagem import itens_do_json
from app.domain.passagem.resumo_da_live import (
    DURACAO_DE_FABRICA,
    DuracaoAlvo,
    exigir_fala_para_o_alvo,
)
from app.domain.projeto.retomada_da_live import tem_transcricao_gravada
from app.infrastructure import duracao_do_resumo_store
from app.models import Montagem, Projeto, StatusProjeto, Tema
from app.services import live_do_resumo, resumo_da_live
from app.services.live_do_resumo import LiveDoResumo
from app.services.projeto import ProjetoService
from app.services.tasks import fire_and_forget
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

_EM_PREPARO = (StatusProjeto.PENDENTE, StatusProjeto.BAIXANDO, StatusProjeto.TRANSCREVENDO)

# Só memória, como a própria chamada: reiniciar o backend devolve o "Montar resumo".
_gerando: set[str] = set()
_falhas: dict[str, str] = {}


@dataclass(frozen=True)
class ResumoPronto:
    tema_id: str
    tema: str
    passagens: int


@dataclass(frozen=True)
class ResumoDaLive:
    gerando: bool
    # Por que a última tentativa não deu certo; vazio se deu, ou se não houve.
    falha: str
    # Por que hoje não dá para pedir, com a saída; vazio se dá.
    impedimento: str
    # O mais novo primeiro.
    resumos: list[ResumoPronto]
    duracao: DuracaoAlvo


async def ler(projeto_id: str) -> ResumoDaLive:
    gerando = projeto_id in _gerando
    async with AsyncSessionLocal() as db:
        url = await db.scalar(select(Projeto.youtube_url).where(Projeto.id == projeto_id))
        if url is None:
            raise NaoEncontrado("Projeto não encontrado")
        return ResumoDaLive(
            gerando=gerando,
            falha=_falhas.get(projeto_id, ""),
            # Enquanto gera, a tela pergunta a cada poucos segundos e não oferece o botão.
            impedimento="" if gerando else await _impedimento(db, projeto_id),
            resumos=await _prontos(db, url),
            duracao=_duracao_do_canal(),
        )


async def _prontos(db: AsyncSession, url: str) -> list[ResumoPronto]:
    try:
        video_id = id_do_video(url)
    except PedidoInvalido:
        return []  # vídeo montado, ou endereço de que não se guarda passagem
    linhas = await db.execute(
        select(Tema, Montagem.itens)
        .join(Montagem, Montagem.tema_id == Tema.id)
        .where(Montagem.resumo_da_live == video_id)
        .order_by(Tema.criado_em.desc(), Tema.chave.desc())
    )
    return [ResumoPronto(t.id, t.nome, len(itens_do_json(itens))) for t, itens in linhas.all()]


async def _impedimento(db: AsyncSession, projeto_id: str) -> str:
    # Só o começo da transcrição, que tem megabytes: basta para saber se ela existe.
    comeco = func.substr(func.trim(Projeto.transcricao_raw), 1, 16)
    linha = await db.execute(
        select(Projeto.montagem, Projeto.status, Projeto.rebaixando_video, comeco).where(
            Projeto.id == projeto_id
        )
    )
    lida = linha.one_or_none()
    if lida is None:
        raise NaoEncontrado("Projeto não encontrado")
    montagem, status, rebaixando, transcricao = lida
    if montagem is not None:
        return "Este vídeo já foi montado com passagens: o resumo é feito de uma live."
    if status in _EM_PREPARO:
        return "A live ainda está sendo preparada. Espere a transcrição ficar pronta."
    if not tem_transcricao_gravada(transcricao):
        return 'Esta live não tem transcrição. Use "Refazer transcrição", no menu "Mais".'
    if rebaixando:
        return "O vídeo da live está sendo baixado de novo. Espere terminar."
    if await ProjetoService.obter_video_proxy_path(projeto_id, db) is None:
        return (
            "O vídeo desta live não está no computador. "
            'Use "Baixar de novo", no cartão dela na Biblioteca.'
        )
    return ""


async def pedir(projeto_id: str, *, min_min: int, max_min: int) -> None:
    """Monta um resumo novo em segundo plano. Dois pedidos ao mesmo tempo contam como um."""
    if projeto_id in _gerando:
        return
    # Toma o lugar antes da primeira espera: dois cliques não passam juntos.
    _gerando.add(projeto_id)
    try:
        alvo = DuracaoAlvo(min_min, max_min)
        async with AsyncSessionLocal() as db:
            if motivo := await _impedimento(db, projeto_id):
                raise PedidoInvalido(motivo)
            live = await live_do_resumo.ler_a_live(db, projeto_id)
        exigir_fala_para_o_alvo(live.falas, alvo)
        duracao_do_resumo_store.gravar(*_banco_e_canal(), min_min=min_min, max_min=max_min)
    except BaseException:
        _gerando.discard(projeto_id)
        raise
    _falhas.pop(projeto_id, None)
    tarefa = fire_and_forget(_gerar(live, alvo), name=f"{NOME_DO_RESUMO}{projeto_id[:8]}")
    # No callback, e não num `finally`: cancelada antes de começar, a tarefa não passa por ele.
    tarefa.add_done_callback(lambda _t: _gerando.discard(projeto_id))


async def _gerar(live: LiveDoResumo, alvo: DuracaoAlvo) -> None:
    try:
        await resumo_da_live.gerar(live, alvo)
    except Exception as erro:
        _falhas[live.projeto_id] = str(erro) or type(erro).__name__
        raise


def _duracao_do_canal() -> DuracaoAlvo:
    gravada = duracao_do_resumo_store.ler(*_banco_e_canal())
    return DuracaoAlvo(*gravada) if gravada else DURACAO_DE_FABRICA


def _banco_e_canal() -> tuple[Path, str]:
    return channel_paths.settings_db_path(), channel_paths.active_channel_root().name
