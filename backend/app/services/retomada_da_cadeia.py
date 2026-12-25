"""No boot, retomar a cadeia da análise que o reinício interrompeu (RN-61).

No boot nenhuma tarefa de fundo está viva, então toda live em `analisando` é órfã, como
a de `transcrevendo` (D-1287). A que pediu a cadeia continua de onde parou. A antiga, em
`pronto`, não pediu: atualizar o app não a analisa sozinha.
"""

from __future__ import annotations

from app.database import AsyncSessionLocal
from app.domain.projeto import cadeia_da_analise as dominio
from app.models import Projeto, StatusProjeto
from app.services import cadeia_da_analise
from app.services.ciclo_de_vida import mudar_projeto
from sqlalchemy import Select, or_, select
from sqlalchemy.orm import defer

ANALISE_INTERROMPIDA = (
    "A análise foi interrompida pelo reinício do app. Use 'Reiniciar' para analisar de novo."
)
DOWNLOAD_INTERROMPIDO = (
    "O download foi interrompido pelo reinício do app. Use 'Reiniciar' para baixar de novo."
)

_BAIXANDO = (StatusProjeto.PENDENTE, StatusProjeto.BAIXANDO)
_TRANSCRITA = (StatusProjeto.PRONTO, StatusProjeto.ANALISADO)


async def retomar_interrompidas() -> list[str]:
    """Destrava as lives que o reinício pegou no meio e devolve as que continuam."""
    a_continuar: list[str] = []
    async with AsyncSessionLocal() as db, db.begin():
        projetos = await db.execute(_interrompidas())
        for projeto in projetos.scalars():
            _destravar(projeto)
            cadeia = dominio.ler(projeto.cadeia_da_analise)
            if cadeia is not None and cadeia.aberta and projeto.status in _TRANSCRITA:
                a_continuar.append(projeto.id)
    return [
        projeto_id for projeto_id in a_continuar if await cadeia_da_analise.continuar(projeto_id)
    ]


def _interrompidas() -> Select[tuple[Projeto]]:
    # Passa por toda live que já teve a cadeia: sem a transcrição, que são megabytes em cada.
    return (
        select(Projeto)
        .options(defer(Projeto.transcricao_raw, raiseload=True))
        .where(
            or_(
                Projeto.status == StatusProjeto.ANALISANDO,
                Projeto.cadeia_da_analise.is_not(None),
            )
        )
    )


def _destravar(projeto: Projeto) -> None:
    """Tira a live do status que só uma tarefa viva encerraria, dizendo o que faltou."""
    if projeto.status in _BAIXANDO:
        mudar_projeto(projeto, StatusProjeto.ERRO, origem="boot")
        projeto.erro_msg = DOWNLOAD_INTERROMPIDO
        return
    if projeto.status != StatusProjeto.ANALISANDO:
        return
    cadeia_da_analise.soltar_de_analisando(projeto)
    if projeto.cadeia_da_analise is None and projeto.status == StatusProjeto.PRONTO:
        # Análise avulsa, sem a cadeia para continuá-la: em `pronto` pareceria nunca pedida.
        mudar_projeto(projeto, StatusProjeto.ERRO, origem="boot")
        projeto.erro_msg = ANALISE_INTERROMPIDA
