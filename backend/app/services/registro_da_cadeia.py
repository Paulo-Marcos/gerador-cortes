"""A cadeia gravada na live (RN-61): ler, alterar e continuar.

Separado do executor (`cadeia_da_analise`) porque a ingestão pede a cadeia ao criar a
live e a continua no fim, e o executor importa a análise, que importa a ingestão: um
import de volta, mesmo tardio, fecharia um ciclo (D-695). Por isso é o executor que se
liga aqui, ao ser importado.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable

from app.database import AsyncSessionLocal
from app.domain.compartilhado.provider_ia import ProviderIA
from app.domain.projeto import cadeia_da_analise as dominio
from app.domain.projeto.cadeia_da_analise import Cadeia, PlanoDaCadeia
from app.models import Projeto
from app.services.canal import ia_por_etapa
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

_executores: list[Callable[[str], Awaitable[bool]]] = []


def ligar_executor(continuar: Callable[[str], Awaitable[bool]]) -> None:
    _executores[:] = [continuar]


def plano_de_agora() -> PlanoDaCadeia:
    """RN-89: as IAs que o canal escolheu, para a cadeia que está sendo pedida agora."""
    ias = ia_por_etapa.ler()
    return PlanoDaCadeia(
        analise=ias.da_analise, trechos=ias.fixa_dos_trechos, assuntos=ias.dos_assuntos
    )


def pedir_a_cadeia() -> str:
    """O valor da coluna para a live que nasce pedindo a cadeia inteira, com o mapa (RN-75)."""
    cadeia = dominio.nova_cadeia(plano_de_agora())
    cadeia.faltam_assuntos = True
    return dominio.gravar(cadeia)


def retomar_a_cadeia(projeto: Projeto) -> None:
    """O operador mandou reiniciar a live em erro: ela segue até os trechos. Quem chama grava."""
    projeto.cadeia_da_analise = dominio.gravar(
        dominio.retomar(dominio.ler(projeto.cadeia_da_analise), plano_de_agora())
    )


async def dar_baixa(db: AsyncSession, projeto_id: str, ia: ProviderIA) -> None:
    """Esta IA analisou a live fora da cadeia (um botão, a reanálise): não falta mais.

    Sem isto a tela seguiria dizendo que ela falhou, e o "Repetir o que faltou" pagaria a
    mesma análise de novo. A live que nunca pediu a cadeia continua sem ela.
    """
    # Relê: a análise leva minutos, e a sessão de quem pediu guarda a live de antes dela.
    projeto = await db.get(Projeto, projeto_id, populate_existing=True)
    cadeia = dominio.ler(projeto.cadeia_da_analise) if projeto else None
    if projeto is not None and cadeia is not None:
        cadeia.concluir(ia)
        projeto.cadeia_da_analise = dominio.gravar(cadeia)
        await db.commit()


async def ler_da_live(projeto_id: str) -> Cadeia | None:
    async with AsyncSessionLocal() as db:
        projeto = await db.get(Projeto, projeto_id)
        return dominio.ler(projeto.cadeia_da_analise) if projeto else None


async def alterar(projeto_id: str, mudanca: Callable[[Cadeia], None]) -> Cadeia | None:
    """Aplica `mudanca` ao que está gravado agora e devolve o resultado."""
    async with AsyncSessionLocal() as db, db.begin():
        projeto = await db.get(Projeto, projeto_id)
        cadeia = dominio.ler(projeto.cadeia_da_analise) if projeto else None
        if projeto is None or cadeia is None:
            return None
        mudanca(cadeia)
        projeto.cadeia_da_analise = dominio.gravar(cadeia)
        return cadeia


async def continuar_depois_da_transcricao(projeto_id: str) -> None:
    """A transcrição acabou de ser gravada: a cadeia pedida segue para as IAs, já sem as
    falhas de antes, que eram da falta dela.

    Não levanta: a live está transcrita, e a falha em disparar não pode levá-la a `erro`.
    O pedido continua gravado, então o próximo boot a retoma.
    """
    try:
        await alterar(projeto_id, lambda c: c.falhas.clear())
        for continuar in _executores:
            await continuar(projeto_id)
    except Exception:  # noqa: BLE001 — ver a docstring
        logger.exception("[Cadeia] não disparei a análise da live %s", projeto_id[:8])
