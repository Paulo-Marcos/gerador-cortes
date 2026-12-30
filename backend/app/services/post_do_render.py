"""O texto que falta, escrito enquanto o short renderiza (RN-91).

O render final é o gesto em que o operador diz "este vai", e o título não depende do
arquivo: os minutos do render são o tempo em que ele se escreve. O disparo mora aqui, e
não na tela, porque há vários botões de renderizar e cada um teria a sua cópia da regra.

O que está em voo e por que falhou ficam em memória, como o andamento do render. O app
reiniciado esquece o motivo, e a tela ainda sabe que falta o texto: isso está no banco.
"""

from __future__ import annotations

import logging

from app.domain.compartilhado.erros import PedidoInvalido, ServicoExternoFalhou
from app.domain.compartilhado.provider_ia import ProviderIA
from app.infrastructure.causa_da_falha import ErroDoCli
from app.services import metadados_short
from app.services.tasks import fire_and_forget

logger = logging.getLogger(__name__)

SEM_TITULO_NA_RESPOSTA = "A IA respondeu sem um título aproveitável."

_escrevendo: set[str] = set()
_falhas: dict[str, str] = {}


def escrever_se_faltar(short_id: str) -> None:
    """Manda a IA escrever o post em segundo plano; quem já tem, ou já está em voo, fica."""
    if short_id in _escrevendo:
        return
    _comecar(short_id)
    tarefa = fire_and_forget(_escrever(short_id), name=f"post-do-short-{short_id[:8]}")
    # No fim da tarefa, e não num `finally` dela: cancelada antes de começar, ela nem entra.
    tarefa.add_done_callback(lambda _: _escrevendo.discard(short_id))


async def _escrever(short_id: str) -> None:
    try:
        if (await metadados_short.obter(short_id))["gerado"]:
            return
        # Sem dizer qual IA: vale o padrão da etapa.
        post = await metadados_short.gerar_post(short_id, so_o_que_falta=True)
        if not post["gerado"]:
            _falhas[short_id] = SEM_TITULO_NA_RESPOSTA
    except Exception as exc:  # noqa: BLE001 — o vídeo sai assim mesmo, e a tela conta o motivo
        logger.exception("[PostDoRender] short=%s ficou sem texto", short_id[:8])
        _falhas[short_id] = str(exc) or type(exc).__name__


async def escrever_a_pedido(short_id: str, provider: ProviderIA | None) -> dict:
    """O botão "Escrever o post": reescreve, mas nunca ao mesmo tempo que o automático.

    Levanta o que `gerar_post` levanta, `PedidoInvalido` com um texto já em voo e
    `ServicoExternoFalhou` quando a IA não respondeu, para a tela dizer o motivo.
    """
    if short_id in _escrevendo:
        raise PedidoInvalido("A IA já está escrevendo o texto deste short. Espere ela terminar.")
    _comecar(short_id)
    try:
        return await metadados_short.gerar_post(short_id, provider)
    except ErroDoCli as erro:
        raise ServicoExternoFalhou(str(erro)) from erro
    finally:
        _escrevendo.discard(short_id)


async def ler(short_id: str) -> dict:
    """O post gravado, e em que pé está a escrita dele."""
    post = await metadados_short.obter(short_id)
    return {
        **post,
        "escrevendo": short_id in _escrevendo,
        "erro": "" if post["gerado"] else _falhas.get(short_id, ""),
        "sem_titulo": await metadados_short.so_tem_o_rotulo(short_id),
    }


def _comecar(short_id: str) -> None:
    _escrevendo.add(short_id)
    _falhas.pop(short_id, None)
