"""RN-90: a outra IA faz a etapa quando a escolhida está fora e ninguém pediu uma pelo nome.

"Fora" é o que repetir agora não resolve: o limite da assinatura, a suspensão (RN-52), o CLI
ausente ou sem login. A resposta ruim não conta: a IA respondeu, e a outra custaria outra
chamada para talvez errar igual.

A etapa inteira roda de novo com a outra. Isso não grava duas vezes porque toda etapa só
grava depois da última resposta da IA. Quem chama é `ia_por_etapa`, que sabe se houve pedido.
"""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TypeVar

from app.domain.compartilhado.erros import ConfiguracaoAusente, ServicoExternoFalhou
from app.domain.compartilhado.provider_ia import ProviderIA
from app.infrastructure import causa_da_falha, disjuntor_ia
from app.infrastructure.disjuntor_ia import NOME_NA_TELA

logger = logging.getLogger(__name__)

T = TypeVar("T")

_POR_QUE: dict[str, str] = {
    causa_da_falha.LIMITE_DA_ASSINATURA: "está no limite",
    causa_da_falha.SEM_LOGIN: "está sem login",
    causa_da_falha.CONFIGURACAO: "não está configurado neste computador",
}
_SUSPENSA = "está suspenso"


class NenhumaIaAtendeu(causa_da_falha.ErroDoCli):
    """A da etapa está fora e a outra também falhou: a mensagem leva os dois motivos."""


@dataclass(frozen=True)
class Troca:
    de: ProviderIA
    para: ProviderIA
    motivo: str
    etapa: str


# Só memória, como a suspensão (RN-44): serve para avisar, e a telemetria guarda o resto.
_trocas: Counter[Troca] = Counter()


def avisos() -> list[str]:
    """Uma frase por motivo: "O Claude está no limite; o Gemini fez: Cenas (2), Post do short."."""
    grupos: dict[tuple[ProviderIA, ProviderIA, str], list[str]] = {}
    for troca, vezes in _trocas.items():
        feito = f"{troca.etapa} ({vezes})" if vezes > 1 else troca.etapa
        grupos.setdefault((troca.de, troca.para, troca.motivo), []).append(feito)
    return [
        f"O {NOME_NA_TELA[de]} {motivo}; o {NOME_NA_TELA[para]} fez: {', '.join(feitos)}."
        for (de, para, motivo), feitos in grupos.items()
    ]


def dispensar_avisos() -> None:
    _trocas.clear()


def por_que_esta_fora(erro: BaseException) -> str | None:
    """Por que a IA está fora, ou None se a falha é de outra natureza e não pede troca."""
    atual: BaseException | None = erro
    # Alguns services embrulham a falha do CLI num erro próprio; a origem segue no `__cause__`.
    while atual is not None:
        if isinstance(atual, (causa_da_falha.ErroDoCli, ConfiguracaoAusente)):
            motivo = _POR_QUE.get(causa_da_falha.descrever(atual).causa)
            return motivo or (_SUSPENSA if isinstance(atual, disjuntor_ia.IaSuspensa) else None)
        atual = atual.__cause__
    return None


async def com_a_outra_de_reserva(
    ia: ProviderIA, etapa: str, gerar: Callable[[ProviderIA], Awaitable[T]]
) -> tuple[T, ProviderIA]:
    """Roda `gerar` com `ia` ou, com ela fora, uma vez com a outra. Devolve quem atendeu."""
    outra: ProviderIA = "gemini" if ia == "claude" else "claude"
    suspensas = {s.provider: s for s in disjuntor_ia.suspensoes()}
    if outra in suspensas:
        return await gerar(ia), ia
    if suspensao := suspensas.get(ia):
        motivo, detalhe = _POR_QUE.get(suspensao.causa, _SUSPENSA), suspensao.mensagem
    else:
        try:
            # O lote não espera o "Retomar" de uma IA suspensa se a outra pode fazer.
            with disjuntor_ia.sem_esperar():
                return await gerar(ia), ia
        except Exception as erro:
            fora = por_que_esta_fora(erro)
            if fora is None:
                raise
            motivo, detalhe = fora, str(erro)
    logger.warning("[IA] %s: %s %s; vai com %s", etapa, ia, motivo, outra)
    try:
        with disjuntor_ia.como_reserva():
            resultado = await gerar(outra)
    except (causa_da_falha.ErroDoCli, ServicoExternoFalhou, ConfiguracaoAusente) as erro:
        duas_fora = por_que_esta_fora(erro) and disjuntor_ia.esta_suspensa(ia)
        if duas_fora and disjuntor_ia.espera_a_retomada():
            # O lote espera o "Retomar" da sua, como sem a troca (RN-52).
            return await gerar(ia), ia
        raise NenhumaIaAtendeu(
            f"{NOME_NA_TELA[ia]}: {detalhe} {NOME_NA_TELA[outra]}: {erro}",
            causa=causa_da_falha.descrever(erro).causa,
        ) from erro
    _trocas[Troca(ia, outra, motivo, etapa)] += 1
    return resultado, outra
