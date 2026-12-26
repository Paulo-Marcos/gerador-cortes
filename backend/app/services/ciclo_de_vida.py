"""Mudanças de status feitas pelo próprio sistema, passando pelo domínio (D-665).

As regras vivem em `domain/corte/ciclo_corte.py` e `domain/projeto/ciclo_projeto.py`. Aqui
fica a política de quem aplica: nos caminhos em segundo plano (ingestão,
análise, render, export) uma transição fora da tabela vira AVISO no log, não
exceção. Derrubar um download de uma hora porque a tabela não previu um salto
seria trocar um defeito de cadastro por um defeito de produção; o aviso mostra
o caminho que a tabela ainda não conhece, para ele ser decidido.

Os pedidos do operador (PATCH, /aprovar) não passam por aqui: eles são
recusados com 400, porque quem pediu está olhando e pode corrigir.
"""

import logging

from app.database import AsyncSessionLocal
from app.domain.compartilhado.erros import NaoEncontrado
from app.domain.corte import ciclo_corte
from app.domain.passagem.video_montado import recusar_se_montado
from app.domain.projeto import ciclo_projeto
from app.models import Projeto
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


def _valor(status) -> str:
    # Em memória o status pode ser o enum; `str()` de um enum misto devolve
    # "StatusProjeto.PRONTO" no Python 3.13, não "pronto".
    return getattr(status, "value", status)


def marcar_corte(corte, novo, *, origem: str) -> None:
    """Muda o status do corte a pedido do sistema, avisando se a tabela não prevê."""
    atual, alvo = _valor(corte.status), _valor(novo)
    if not ciclo_corte.sistema_pode_marcar(atual, alvo):
        logger.warning(
            "[ciclo] corte %s: %s -> %s fora da tabela (origem: %s)",
            corte.id,
            atual,
            alvo,
            origem,
        )
    corte.status = novo


async def exigir_a_live(db: AsyncSession, projeto_id: str) -> Projeto:
    """A live em que a resposta da IA vai ser gravada; levanta se foi removida na espera.

    Chamar com os cortes já na sessão: esta leitura os descarrega antes, o que toma a escrita
    do SQLite, e a live não pode sumir entre a conferência e o commit.
    """
    projeto = await db.get(Projeto, projeto_id, populate_existing=True)
    if projeto is None:
        raise NaoEncontrado("A live foi removida enquanto a IA respondia. Nada foi gravado.")
    return projeto


def exigir_live_do_youtube(projeto: Projeto) -> Projeto:
    """O próprio projeto, ou o motivo de isto não valer para um vídeo montado (RN-69)."""
    recusar_se_montado(getattr(projeto, "montagem", None))
    return projeto


async def live_a_analisar(db: AsyncSession, projeto_id: str) -> Projeto | None:
    """O projeto, se existir; levanta se for um vídeo montado, que não se analisa (RN-69)."""
    projeto = await db.get(Projeto, projeto_id)
    return projeto and exigir_live_do_youtube(projeto)


async def exigir_que_se_analise(projeto_id: str) -> None:
    """Levanta se for um vídeo montado; para a rota que não abre sessão (ADR-0016, RN-69)."""
    async with AsyncSessionLocal() as db:
        await live_a_analisar(db, projeto_id)


def mudar_projeto(projeto, novo, *, origem: str) -> None:
    """Muda o status do projeto, avisando se a tabela não prevê a transição."""
    atual, alvo = _valor(projeto.status), _valor(novo)
    if not ciclo_projeto.transicao_permitida(atual, alvo):
        logger.warning(
            "[ciclo] projeto %s: %s -> %s fora da tabela (origem: %s)",
            projeto.id,
            atual,
            alvo,
            origem,
        )
    projeto.status = novo
