"""O crédito das lives na descrição do corte, e o que ainda falta creditar (RN-71)."""

from __future__ import annotations

from app.domain.passagem.credito_das_lives import (
    LiveDeOrigem,
    creditar,
    lives_de_origem,
    sem_credito,
)
from app.infrastructure.channel_config_loader import CREDITOS_TEMPLATE
from app.models import Corte, Projeto
from app.services.capitulos_do_corte import LIMITE_DA_DESCRICAO
from sqlalchemy.ext.asyncio import AsyncSession


def montar_creditos(
    projeto: Projeto, corte: Corte, link_live: str, sinopse: str, capitulos: str, hashtags: str
) -> str:
    """O texto de créditos do canal com o link da live ou, no vídeo montado, com a lista delas.

    A lista cabe no que os outros blocos da descrição deixam livre.
    """
    lives = _lives_do_corte(projeto, corte)
    if not lives:
        return CREDITOS_TEMPLATE.format(link_live=link_live) if link_live else ""
    # Cada bloco vai seguido de uma linha em branco.
    ocupado = sum(len(bloco.encode()) + 2 for bloco in (sinopse, capitulos, hashtags) if bloco)
    # As linhas de capítulo mudam com o vídeo (RN-74): passada uma hora, "59:59" vira "01:00:00".
    ocupado += len(":00") * capitulos.count("\n")
    return creditar(CREDITOS_TEMPLATE, lives, LIMITE_DA_DESCRICAO - ocupado)


def _lives_do_corte(projeto: Projeto, corte: Corte) -> list[LiveDeOrigem]:
    """As lives de um corte de vídeo montado (RN-71); vazio no corte de uma live."""
    montado = projeto.video_montado
    if montado is None:
        return []
    return lives_de_origem(montado.itens_no_trecho(corte.inicio_seg, corte.fim_seg))


async def lives_sem_credito(db: AsyncSession, corte: Corte, descricao: str) -> list[str] | None:
    """As que o operador ainda precisa creditar à mão; `None` se o corte é de uma live."""
    projeto = await db.get(Projeto, corte.projeto_id)
    if projeto is None or projeto.montagem is None:
        return None
    return sem_credito(_lives_do_corte(projeto, corte), descricao)
