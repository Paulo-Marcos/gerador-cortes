"""Transcrever no computador uma live já baixada, sem prender quem pediu (RN-49, D-1286).

Na ingestão a transcrição no computador roda dentro da própria tarefa de fundo. Aqui
é o caso da live que já passou por ela: o "Refazer transcrição" e os trechos acham a
legenda do YouTube faltando, sem fala ou bloqueada. São dezenas de minutos de CPU:
quem pediu recebe a resposta na hora, e a barra "Transcrevendo" da tela da live
acompanha pelo canal de progresso.

O status do projeto não muda (o ciclo não leva `pronto` nem `analisado` de volta a
`transcrevendo`, D-665). No fim a transcrição é gravada e copiada para os cortes,
como no "Refazer transcrição"; o projeto em `erro` por falta de legenda volta a
`pronto` (RN-02) e segue para as IAs, se pediu a cadeia (RN-61).
"""

import asyncio
import logging

from app.core.channel_paths import resolver_do_projeto
from app.core.logging import operational_error
from app.database import AsyncSessionLocal
from app.domain.projeto.transcricao_utils import TranscricaoIndisponivelError
from app.models import Projeto, StatusProjeto
from app.services import progresso_do_projeto
from app.services.ciclo_de_vida import mudar_projeto
from app.services.projeto import ProjetoService
from app.services.registro_da_cadeia import continuar_depois_da_transcricao
from app.services.tasks import fire_and_forget
from app.services.transcricao_interrompida import encerrando_se_cancelada
from app.services.transcricao_local import pode_transcrever, transcrever_no_lugar_da_legenda

logger = logging.getLogger(__name__)

# Uma por live: o segundo pedido (outro clique, outro corte) espera a mesma.
_em_curso: dict[str, asyncio.Task] = {}

COMECOU = (
    "Comecei a transcrever o áudio no computador: acompanhe a barra 'Transcrevendo' "
    "na tela da live."
)


def em_curso(projeto_id: str) -> bool:
    """Se já há trabalho publicando o progresso desta live.

    Canal aberto é a ingestão (ou outra transcrição) trabalhando nela: uma segunda
    dobraria a CPU e tiraria a barra da tela do canal que segue vivo.
    """
    return projeto_id in _em_curso or progresso_do_projeto.do_projeto(projeto_id) is not None


def iniciar(
    projeto_id: str, arquivo_video_path: str | None, motivo: TranscricaoIndisponivelError
) -> bool:
    """Dispara a transcrição, ou devolve False quando ela não pode rodar.

    `arquivo_video_path` é o caminho como o projeto o grava (relativo à pasta da live,
    D-172). Não pode sem o vídeo no disco ou sem o faster-whisper; aí quem chamou segue
    com o motivo da legenda, como antes. Com a live já em trabalho, devolve True sem
    começar outra: quem pediu acompanha a barra que já anda.
    """
    if em_curso(projeto_id):
        return True
    video_path = str(resolver_do_projeto(arquivo_video_path or "", projeto_id))
    if not arquivo_video_path or not pode_transcrever(video_path):
        return False
    tarefa = fire_and_forget(
        _transcrever_e_gravar(projeto_id, video_path, motivo),
        name=f"transcricao-local-{projeto_id[:8]}",
    )
    _em_curso[projeto_id] = tarefa
    tarefa.add_done_callback(lambda _t: _em_curso.pop(projeto_id, None))
    return True


async def _transcrever_e_gravar(
    projeto_id: str, video_path: str, motivo: TranscricaoIndisponivelError
) -> None:
    canal = progresso_do_projeto.abrir(projeto_id)
    try:
        async with encerrando_se_cancelada(projeto_id, canal):
            transcricao = await transcrever_no_lugar_da_legenda(video_path, motivo, canal)
        await ProjetoService.atualizar_transcricao(projeto_id, transcricao)
        if await _sair_do_erro(projeto_id):
            await continuar_depois_da_transcricao(projeto_id)
        await canal.put({"status": "pronto", "progresso": 100})
    except Exception as exc:  # noqa: BLE001 — tarefa de fundo: a falha vai para a tela
        operational_error("TRANSCRICAO", f"Transcrição no computador de {projeto_id}: {exc}")
        await canal.put({"status": "erro", "mensagem": str(exc)})
    finally:
        progresso_do_projeto.fechar(projeto_id, canal)


async def _sair_do_erro(projeto_id: str) -> bool:
    """RN-02: o projeto em `erro` por falta de legenda volta a `pronto`. Diz se voltou."""
    async with AsyncSessionLocal() as db, db.begin():
        projeto = await db.get(Projeto, projeto_id)
        if projeto is None or projeto.status != StatusProjeto.ERRO:
            return False
        mudar_projeto(projeto, StatusProjeto.PRONTO, origem="transcricao-local")
        projeto.erro_msg = ""
        return True
