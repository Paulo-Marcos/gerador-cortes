"""Ver e encerrar a suspensão da fila de IA (#578, RN-52)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.core.tarefas_ativas import classificar_ia
from app.domain.compartilhado.provider_ia import ProviderIA
from app.infrastructure import disjuntor_ia


@dataclass(frozen=True)
class SuspensaoNaTela:
    provider: ProviderIA
    nome: str
    falhas: int
    causa: str
    mensagem: str
    etapa: str
    desde: datetime


def listar_suspensoes() -> list[SuspensaoNaTela]:
    return [
        SuspensaoNaTela(
            provider=s.provider,
            nome=disjuntor_ia.NOME_NA_TELA[s.provider],
            falhas=s.falhas,
            causa=s.causa,
            mensagem=s.mensagem,
            etapa=classificar_ia(s.etapa)[1],
            desde=s.desde,
        )
        for s in disjuntor_ia.suspensoes()
    ]


def retomar_ia(provider: ProviderIA) -> list[SuspensaoNaTela]:
    """Libera o provider e devolve o que ainda está suspenso."""
    disjuntor_ia.retomar(provider)
    return listar_suspensoes()
