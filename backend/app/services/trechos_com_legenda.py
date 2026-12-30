"""Pedir trechos à IA só com legenda que tem fala (RN-47, D-1283).

Em 09/12/2026 "Gerar trechos" devolveu zero três vezes, em Opus e Gemini: a
legenda da live era só ruído, e a IA leu nove minutos de "Língua estrangeira"
sem ter o que cortar. Agora a legenda da live é medida antes; sem fala, ela é
baixada de novo, e a IA só é chamada se a nova servir.

Mede a live, e não o corte: é a live que foi calibrada, e o lote confere uma vez
só, antes de disparar um corte por corte. Lê pela sessão da requisição, como o
"Refazer transcrição", e a solta antes do download (ADR-0016, D-652).

O download traz só a legenda, sem o chat replay que os trechos não leem, e é um
só por live: dois cliques em cortes da mesma live esperam o mesmo (D-1284).
"""

import asyncio
import json
import logging

from app.domain.compartilhado.erros import NaoEncontrado, PedidoInvalido
from app.domain.projeto.legenda_com_fala import tem_fala
from app.domain.projeto.transcricao_utils import TranscricaoIndisponivelError
from app.infrastructure.disjuntor_ia import como_lote
from app.models import Projeto
from app.services import transcricao_em_segundo_plano
from app.services.canal import ia_por_etapa
from app.services.claude_ia import ProviderIA
from app.services.corte import CorteService
from app.services.ingestao import IngestaoService
from app.services.projeto import ProjetoService
from app.services.tasks import fire_and_forget
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

# O download em voo de cada live. Vale só enquanto baixa: não é cache da legenda.
_baixando: dict[str, asyncio.Task[None]] = {}


async def garantir_legenda_com_fala(db: AsyncSession, projeto_id: str) -> None:
    """Deixa gravada uma legenda com fala (RN-47) ou recusa com o motivo."""
    projeto = await db.get(Projeto, projeto_id)
    if projeto is None:
        raise NaoEncontrado("Projeto não encontrado")
    if tem_fala(_transcricao_gravada(projeto.transcricao_raw)):
        return
    # Daqui em diante, o id que o banco devolveu: é dele que sai o caminho do vídeo,
    # nunca do texto da URL (CodeQL py/path-injection, auditoria da D-1286).
    live, url, video = projeto.id, projeto.youtube_url, projeto.arquivo_video_path
    offset = projeto.legenda_offset_ms
    # Só leu: a transação de leitura não atravessa o download.
    await db.rollback()

    download = _baixando.get(live)
    if download is None:
        download = asyncio.create_task(_baixar_e_gravar(live, url, video, offset))
        _baixando[live] = download
        download.add_done_callback(lambda tarefa: _esquecer(live, tarefa))
    # Blindado: o pedido que desiste (aba fechada) não cancela o do outro clique.
    await asyncio.shield(download)


async def _baixar_e_gravar(projeto_id: str, url: str, video: str, offset: int) -> None:
    logger.info("[Trechos] legenda da live %s sem fala; baixando de novo", projeto_id[:8])
    try:
        transcricao = await IngestaoService._extrair_legenda(
            projeto_id, url, video, legenda_offset_ms=offset, com_chat=False
        )
    except TranscricaoIndisponivelError as exc:
        # RN-49: com o vídeo no disco, a transcrição segue no computador; os trechos
        # esperam por ela, que leva minutos — não cabe numa requisição.
        transcrevendo = transcricao_em_segundo_plano.iniciar(projeto_id, video, exc)
        depois = f" {transcricao_em_segundo_plano.COMECOU}" if transcrevendo else ""
        raise PedidoInvalido(f"Não pedi os trechos à IA. {exc}{depois}") from exc
    await ProjetoService.atualizar_transcricao(projeto_id, transcricao)


def _esquecer(projeto_id: str, tarefa: asyncio.Task[None]) -> None:
    if _baixando.get(projeto_id) is tarefa:
        del _baixando[projeto_id]
    # Se todos os pedidos desistiram, ninguém lê a falha; lida aqui, o asyncio não a
    # acusa no log como exceção esquecida.
    if not tarefa.cancelled():
        tarefa.exception()


async def iniciar_trechos_de_todos(
    db: AsyncSession, projeto_id: str, provider: ProviderIA | None = None
) -> None:
    """Confere a legenda antes de responder; o lote segue em segundo plano."""
    await garantir_legenda_com_fala(db, projeto_id)
    provider = ia_por_etapa.escolher(ia_por_etapa.Etapa.TRECHOS, provider)
    fire_and_forget(
        como_lote(CorteService.analisar_desvios_todos_impl(projeto_id, provider)),
        name=f"desvios-todos-{projeto_id[:8]}",
    )


def _transcricao_gravada(raw: str | None) -> list[dict]:
    try:
        transcricao = json.loads(raw or "[]")
    except json.JSONDecodeError:
        return []
    return transcricao if isinstance(transcricao, list) else []
