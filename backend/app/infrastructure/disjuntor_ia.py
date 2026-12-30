"""O disjuntor da fila de IA: depois de N chamadas seguidas com falha, ninguém mais chama (#578, RN-52).

Um login vencido, uma internet caída ou um CLI quebrado derrubam todas as chamadas do
mesmo jeito, e o lote inteiro falhava, uma a uma, com até 30 min de espera cada. Aqui a
N-ésima falha suspende o provider até o operador clicar em "Retomar": só ele sabe se a
causa já passou.

Conta CHAMADAS, não tentativas. As novas tentativas de uma chamada existem para
atravessar um tropeço do servidor, e sozinhas não suspendem nada. Mas a chamada conta
desde a primeira tentativa que falha: num lote disparado de uma vez elas se revezam na
fila, e esperar cada uma desistir deixaria sair uma tentativa de cada antes do aviso.

O estado vive na memória, como a fila que ele segura (RN-44), e por event loop.
"""

from __future__ import annotations

import asyncio
from collections.abc import Coroutine, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, TypeVar

from app.config import settings
from app.core.por_loop import PorLoop
from app.domain.compartilhado.provider_ia import ProviderIA
from app.infrastructure import causa_da_falha

NOME_NA_TELA: dict[ProviderIA, str] = {"claude": "Claude", "gemini": "Gemini"}

T = TypeVar("T")

# O lote em segundo plano espera o "Retomar" e continua de onde parou. Quem tem alguém
# (ou um render) esperando a resposta é recusado na hora, com o motivo.
_espera_a_retomada: ContextVar[bool] = ContextVar("espera_a_retomada", default=False)

# A IA chamada no lugar da outra (RN-90) pode ser uma que o operador nem usa.
_como_reserva: ContextVar[bool] = ContextVar("como_reserva", default=False)
_NAO_E_USADA = (causa_da_falha.CONFIGURACAO, causa_da_falha.SEM_LOGIN)


class IaSuspensa(causa_da_falha.ErroDoCli):
    """A chamada nem saiu: o disjuntor está aberto."""


@dataclass(frozen=True)
class Suspensao:
    """Por que o provider está suspenso, para o aviso da tela."""

    provider: ProviderIA
    falhas: int
    causa: str
    mensagem: str
    etapa: str | None
    desde: datetime


class Disjuntor:
    """As falhas seguidas de um provider e a suspensão que elas causam."""

    def __init__(self, provider: ProviderIA) -> None:
        self._provider: ProviderIA = provider
        self._falhando: set[Chamada] = set()
        self._retomada = asyncio.Event()
        self.suspensao: Suspensao | None = None

    def contar_falha(self, chamada: Chamada, erro: Exception) -> None:
        self._falhando.add(chamada)
        if len(self._falhando) < max(1, settings.ia_falhas_seguidas_para_suspender):
            return
        falha = causa_da_falha.descrever(erro)
        self.suspensao = Suspensao(
            provider=self._provider,
            falhas=len(self._falhando),
            causa=falha.causa,
            mensagem=falha.mensagem,
            etapa=chamada.etapa,
            desde=self.suspensao.desde if self.suspensao else datetime.now(UTC),
        )
        self._retomada.clear()

    def contar_acerto(self) -> None:
        self._falhando.clear()

    def retomar(self) -> None:
        """Solta quem esperava. A contagem fica: se a próxima falhar, suspende de novo."""
        self.suspensao = None
        self._retomada.set()

    async def esperar_a_retomada(self) -> None:
        while self.suspensao is not None:
            await self._retomada.wait()


class Chamada:
    """Uma geração vista pelo disjuntor: as novas tentativas dela contam uma vez só."""

    def __init__(self, disjuntor: Disjuntor, etapa: str | None, recusa: type[IaSuspensa]) -> None:
        self._disjuntor = disjuntor
        self._recusa = recusa
        self.etapa = etapa

    @property
    def suspensa(self) -> bool:
        return self._disjuntor.suspensao is not None

    async def passar(self) -> None:
        """Deixa seguir, espera o "Retomar" (lote) ou recusa com o motivo."""
        suspensao = self._disjuntor.suspensao
        if suspensao is None:
            return
        if _espera_a_retomada.get():
            await self._disjuntor.esperar_a_retomada()
            return
        nome = NOME_NA_TELA[suspensao.provider]
        raise self._recusa(
            f"Não chamei o {nome}: {suspensao.falhas} chamadas seguidas falharam e ele está "
            f'suspenso. Resolva a causa e clique em "Retomar o {nome}" no topo da tela. '
            f"Última falha: {suspensao.mensagem}",
            causa=suspensao.causa,
        )

    def falhou(self, erro: Exception) -> None:
        # Sem isto, quem só tem o Claude veria "Gemini suspenso" a cada três trocas.
        if _como_reserva.get() and causa_da_falha.descrever(erro).causa in _NAO_E_USADA:
            return
        self._disjuntor.contar_falha(self, erro)

    def acertou(self) -> None:
        self._disjuntor.contar_acerto()


_disjuntores: PorLoop[dict[ProviderIA, Disjuntor]] = PorLoop(
    lambda: {provider: Disjuntor(provider) for provider in NOME_NA_TELA}
)


def nova_chamada(
    provider: ProviderIA, *, etapa: str | None = None, recusa: type[IaSuspensa] = IaSuspensa
) -> Chamada:
    """A identidade da chamada; `recusa` é o erro que os chamadores do provider conhecem."""
    return Chamada(_disjuntores.obter()[provider], etapa, recusa)


def suspensoes() -> list[Suspensao]:
    return [d.suspensao for d in _disjuntores.obter().values() if d.suspensao is not None]


def esta_suspensa(provider: ProviderIA) -> bool:
    return _disjuntores.obter()[provider].suspensao is not None


def espera_a_retomada() -> bool:
    """Quem está rodando agora é um lote, que espera em vez de ser recusado?"""
    return _espera_a_retomada.get()


@contextmanager
def sem_esperar() -> Iterator[None]:
    """Dentro do lote, a chamada volta a ser recusada na hora: há outra IA para tentar (RN-90)."""
    antes = _espera_a_retomada.set(False)
    try:
        yield
    finally:
        _espera_a_retomada.reset(antes)


@contextmanager
def como_reserva() -> Iterator[None]:
    """Dentro dele, a IA não instalada ou sem login não conta para a suspensão (RN-90)."""
    antes = _como_reserva.set(True)
    try:
        yield
    finally:
        _como_reserva.reset(antes)


def retomar(provider: ProviderIA) -> None:
    _disjuntores.obter()[provider].retomar()


async def como_lote(trabalho: Coroutine[Any, Any, T]) -> T:
    """Roda `trabalho` esperando o "Retomar" a cada chamada de IA, em vez de falhar."""
    antes = _espera_a_retomada.set(True)
    try:
        return await trabalho
    finally:
        # Quem segue na mesma tarefa depois do lote volta a ser recusado na hora (RN-75).
        _espera_a_retomada.reset(antes)
