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

from app.database import AsyncSessionLocal
from app.models import Projeto, StatusProjeto
from app.services.ciclo_de_vida import mudar_projeto
from sqlalchemy import select

# Com o vídeo registrado, o Refazer transcreve no computador sem rebaixar nada.
MOTIVO_COM_VIDEO = (
    "A transcrição foi interrompida pelo reinício do app. "
    "Use 'Refazer transcrição' na tela da live: o vídeo já está no disco."
)
# Sem ele (o reinício pegou o instante entre baixar e registrar), só o
# "Reiniciar falhados" da Biblioteca pega a live: ele busca `erro` sem vídeo.
MOTIVO_SEM_VIDEO = (
    "A transcrição foi interrompida pelo reinício do app antes de o vídeo ser registrado. "
    "Use 'Reiniciar falhados' na Biblioteca."
)

# Vale para a Fila e para o fechamento do app, que também cancela as tarefas.
MOTIVO_CANCELADA = (
    "A transcrição no computador foi interrompida antes do fim. "
    "Use 'Refazer transcrição' na tela da live: o vídeo já está no disco."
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


async def registrar_cancelamento(projeto_id: str) -> None:
    """Passa para `erro` a live cuja transcrição na ingestão foi cancelada.

    O vídeo já foi registrado antes de a transcrição começar (`processar_projeto`).
    """
    async with AsyncSessionLocal() as db, db.begin():
        projeto = await db.get(Projeto, projeto_id)
        if projeto is not None and projeto.status == StatusProjeto.TRANSCREVENDO:
            mudar_projeto(projeto, StatusProjeto.ERRO, origem="cancelamento")
            projeto.erro_msg = MOTIVO_CANCELADA
