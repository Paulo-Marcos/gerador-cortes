"""Destravar a live que ficou em `transcrevendo` sem ninguém transcrevendo (D-1287, D-1292).

Só a tarefa de fundo da ingestão tira o projeto de `transcrevendo`: para `pronto`
no fim, para `erro` na falha. Se o backend reinicia no meio, a tarefa morre com o
processo e o status fica para sempre, porque nem o "Refazer transcrição" nem o
"Reiniciar falhados" aceitam `transcrevendo`. Com a transcrição no computador
(RN-49, D-1286), que leva cerca de 40 min numa live de 76 min, a janela deixou de
ser de segundos.

No boot nenhuma tarefa de fundo está viva (o processo acabou de nascer, e a troca
de canal só vale no próximo reinício), então todo `transcrevendo` é órfão. Ele vai
para `erro`, que o ciclo já prevê (D-665), com o motivo dizendo qual botão usar.

Cancelar a transcrição pela Fila deixava a live no mesmo lugar, sem reinício nenhum
(D-1292): a tarefa sai pelo cancelamento, que não passa pela falha da ingestão.
"""

import asyncio
from collections.abc import AsyncIterator, Coroutine
from contextlib import asynccontextmanager
from typing import Any, TypeVar

from app.database import AsyncSessionLocal
from app.models import Projeto, StatusProjeto
from app.services.ciclo_de_vida import mudar_projeto
from app.services.progresso_do_projeto import CanalDeProgresso
from sqlalchemy import select

_T = TypeVar("_T")

# Com o vídeo registrado, o Refazer transcreve no computador sem rebaixar nada.
MOTIVO_COM_VIDEO = (
    "A transcrição foi interrompida pelo reinício do app. "
    "Use 'Refazer transcrição' na tela da live: o vídeo já está no disco."
)
# Sem ele (o reinício pegou o instante entre baixar e registrar), não há tela da live
# para refazer: o "Reiniciar falhados" da Biblioteca baixa de novo (D-1313).
MOTIVO_SEM_VIDEO = (
    "A transcrição foi interrompida pelo reinício do app antes de o vídeo ser registrado. "
    "Use 'Reiniciar falhados' na Biblioteca."
)

# Os mesmos dois casos para quem cancela: pela Fila, ou fechando o app.
CANCELADA_COM_VIDEO = (
    "A transcrição foi interrompida antes do fim. "
    "Use 'Refazer transcrição' na tela da live: o vídeo já está no disco."
)
CANCELADA_SEM_VIDEO = (
    "A transcrição foi interrompida antes de o vídeo ser registrado. "
    "Use 'Reiniciar falhados' na Biblioteca."
)


async def destravar_transcricoes_interrompidas() -> int:
    """Passa para `erro` toda live em `transcrevendo` e devolve quantas eram."""
    async with AsyncSessionLocal() as db, db.begin():
        presos = await db.execute(
            select(Projeto).where(Projeto.status == StatusProjeto.TRANSCREVENDO)
        )
        projetos = presos.scalars().all()
        for projeto in projetos:
            mudar_projeto(projeto, StatusProjeto.ERRO, origem="boot")
            projeto.erro_msg = MOTIVO_COM_VIDEO if projeto.arquivo_video_path else MOTIVO_SEM_VIDEO
    return len(projetos)


@asynccontextmanager
async def encerrando_se_cancelada(projeto_id: str, canal: CanalDeProgresso) -> AsyncIterator[None]:
    """Cancelar o que roda aqui dentro tira a live de `transcrevendo` e encerra a barra.

    O status vem antes do aviso: ao recebê-lo, a tela relê o projeto.
    """
    try:
        yield
    except asyncio.CancelledError:
        motivo = await _concluir_apesar_de_cancelar(_registrar_cancelamento(projeto_id))
        canal.put_nowait({"status": "erro", "mensagem": motivo})
        raise


async def _concluir_apesar_de_cancelar(trabalho: Coroutine[Any, Any, _T]) -> _T:
    """Roda `trabalho` até o fim mesmo que a tarefa seja cancelada de novo (D-1295).

    Um segundo cancelamento, colado no primeiro, cairia dentro da gravação do status e a
    cortaria no meio: a live ficaria em `transcrevendo`. O cancelamento extra é absorvido
    porque o `raise` do chamador já devolve a saída que ele pediu.
    """
    tarefa = asyncio.ensure_future(trabalho)
    while not tarefa.done():
        try:
            await asyncio.shield(tarefa)
        except asyncio.CancelledError:
            continue
    return tarefa.result()


async def _registrar_cancelamento(projeto_id: str) -> str:
    """Passa a live de `transcrevendo` para `erro` e devolve o motivo.

    Depois da ingestão o status é outro, e não muda (RN-49).
    """
    async with AsyncSessionLocal() as db, db.begin():
        projeto = await db.get(Projeto, projeto_id)
        if projeto is None:
            return CANCELADA_SEM_VIDEO
        motivo = CANCELADA_COM_VIDEO if projeto.arquivo_video_path else CANCELADA_SEM_VIDEO
        if projeto.status == StatusProjeto.TRANSCREVENDO:
            mudar_projeto(projeto, StatusProjeto.ERRO, origem="cancelamento")
            projeto.erro_msg = motivo
    return motivo
