"""RN-67: um envio por vez para cada vídeo, na memória e no banco.

A memória diz o que sobe AGORA; o banco, o que começou e ninguém sabe como acabou. A marca
do banco é gravada antes de o vídeo subir: se o app fecha no meio, ela fica. Marca sem o
envio na memória é um envio interrompido, e só o operador, olhando o canal, o resolve.

O corte guarda a marca na própria linha; o short, no registro dele em `publicacoes_shorts`,
que a Fila já mostra (RN-54). O robô do TikTok e do Instagram fica fora: tem a vigília dele.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from datetime import datetime

from app.domain.publicacao.envio import (
    CORTE_INTERROMPIDO,
    ITEM_INTERROMPIDO,
    JA_NO_AR,
    JA_SUBINDO,
    EnvioIncerto,
    EnvioNaoLiberado,
)
from app.domain.publicacao.publicacao import ModoPublicacao, Plataforma
from app.domain.publicacao.trava_de_capa import YOUTUBE_LONGO
from app.models import Corte
from app.services import registro_do_lote
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import async_sessionmaker

Enviar = Callable[[], Awaitable[dict]]

_subindo: set[tuple[str, str]] = set()

# Os envios por API que deram certo, na ordem em que acabaram. A senha do pedido é o tamanho
# desta lista quando ele chegou: o que vier depois dela publicou enquanto ele se preparava.
# A ordem é da memória, e não da hora gravada: entre a hora e o commit, o banco não a mostra.
_concluidos: list[tuple[str, str]] = []


def esta_subindo(alvo_id: str, destino: str) -> bool:
    return (alvo_id, destino) in _subindo


def corte_interrompido(corte: Corte) -> bool:
    """O envio ao YouTube começou, não está mais rodando e não deixou o link."""
    return (
        corte.youtube_envio_iniciado_em is not None
        and not corte.youtube_video_id
        and not esta_subindo(corte.id, YOUTUBE_LONGO)
    )


@contextmanager
def _a_vez(alvo_id: str, destino: str) -> Iterator[None]:
    if esta_subindo(alvo_id, destino):
        raise EnvioNaoLiberado(JA_SUBINDO)
    _subindo.add((alvo_id, destino))
    try:
        yield
    finally:
        _subindo.discard((alvo_id, destino))


def pede_conferencia(erro: Exception) -> dict:
    """O que a resposta de erro do envio leva a mais: a mensagem é para o operador agir."""
    return {"para_o_operador": isinstance(erro, EnvioNaoLiberado | EnvioIncerto)}


def pedido() -> int:
    """A senha de quem chegou, para tirar ANTES de ler o banco: ver `do_item`."""
    return len(_concluidos)


def senhas_dos_que_sobem() -> dict[tuple[str, str], int]:
    """Para o lote: a senha de cada (vídeo, destino) que está subindo quando ele é criado.

    O operador ainda não viu esse envio terminar, então "Republicar" não é sobre ele.
    """
    return dict.fromkeys(_subindo, pedido())


async def do_corte(
    sessoes: async_sessionmaker, corte_id: str, executar: Callable, subir: Callable[[], dict]
) -> dict:
    """Sobe o corte ao YouTube na vez dele. Levanta `EnvioNaoLiberado` sem subir nada.

    A marca só sai na recusa clara. No sucesso ela fica, e é inofensiva: quem manda é o
    `youtube_video_id`. Se o link não se gravar, é ela que impede o segundo envio.
    """
    with _a_vez(corte_id, YOUTUBE_LONGO):
        async with sessoes() as db:
            # Confere e marca num passo só: a marca que já está lá é de um envio sem desfecho.
            livre = update(Corte).where(
                Corte.id == corte_id,
                func.coalesce(Corte.youtube_video_id, "") == "",
                Corte.youtube_envio_iniciado_em.is_(None),
            )
            marcado = await db.execute(livre.values(youtube_envio_iniciado_em=datetime.utcnow()))
            await db.commit()
            no_canal = await db.scalar(select(Corte.youtube_video_id).where(Corte.id == corte_id))
        if not marcado.rowcount:
            raise EnvioNaoLiberado(JA_NO_AR if no_canal else CORTE_INTERROMPIDO)
        try:
            return await executar(None, subir)
        except EnvioIncerto:
            raise
        except Exception:
            async with sessoes() as db:
                deste = update(Corte).where(Corte.id == corte_id)
                await db.execute(deste.values(youtube_envio_iniciado_em=None))
                await db.commit()
            raise


async def do_item(
    registro_id: str,
    alvo_tipo: str,
    alvo_id: str,
    plataforma: Plataforma,
    modo: ModoPublicacao,
    subir: Enviar,
    senha: int,
) -> dict:
    """Um item do lote, ou o envio avulso, por API. Levanta `EnvioNaoLiberado` sem subir."""
    if modo is not ModoPublicacao.API:
        return await subir()
    with _a_vez(alvo_id, plataforma.value):
        if await registro_do_lote.envio_sem_desfecho(alvo_id, plataforma):
            raise EnvioNaoLiberado(ITEM_INTERROMPIDO)
        if (alvo_id, plataforma.value) in _concluidos[senha:]:
            raise EnvioNaoLiberado(JA_NO_AR)
        nasceu_aqui = await registro_do_lote.abrir(
            registro_id, alvo_tipo, alvo_id, plataforma, modo.value
        )
        try:
            resultado = await subir()
        except EnvioIncerto as exc:
            await registro_do_lote.pedir_conferencia(registro_id, str(exc))
            raise
        except Exception:
            if nasceu_aqui:  # o avulso recusado não deixa pendência: a tela mostra o motivo
                await registro_do_lote.apagar(registro_id)
            raise
        _concluidos.append((alvo_id, plataforma.value))
        return resultado
