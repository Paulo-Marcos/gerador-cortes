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
_FALHAS_DA_IA = (causa_da_falha.ErroDoCli, ServicoExternoFalhou, ConfiguracaoAusente)


class NenhumaIaAtendeu(causa_da_falha.ErroDoCli, ServicoExternoFalhou):
    """A da etapa está fora e a outra também falhou: a mensagem leva os dois motivos.

    É também erro de domínio: a rota que não o conhece o deixa chegar inteiro à tela.
    """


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


def _na_origem(erro: BaseException, tipos: tuple[type[BaseException], ...]) -> BaseException | None:
    """Alguns services embrulham a falha da IA num erro próprio; a origem segue no `__cause__`."""
    atual: BaseException | None = erro
    while atual is not None and not isinstance(atual, tipos):
        atual = atual.__cause__
    return atual


def por_que_esta_fora(erro: BaseException) -> str | None:
    """Por que a IA está fora, ou None se a falha é de outra natureza e não pede troca."""
    origem = _na_origem(erro, (causa_da_falha.ErroDoCli, ConfiguracaoAusente))
    if origem is None:
        return None
    motivo = _POR_QUE.get(causa_da_falha.descrever(origem).causa)
    return motivo or (_SUSPENSA if isinstance(origem, disjuntor_ia.IaSuspensa) else None)


def _parou_entre_tentativas(ia: ProviderIA, erro: BaseException) -> bool:
    """A suspensão recusou a nova tentativa, e a falha que sobe é a da tentativa de antes."""
    da_ia = _na_origem(erro, (causa_da_falha.ErroDoCli,))
    return getattr(da_ia, "transient", False) and disjuntor_ia.esta_suspensa(ia)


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
            if fora is None and not _parou_entre_tentativas(ia, erro):
                raise
            motivo = fora or _SUSPENSA
            detalhe = str(_na_origem(erro, _FALHAS_DA_IA))
    logger.warning("[IA] %s: %s %s; vai com %s", etapa, ia, motivo, outra)
    try:
        with disjuntor_ia.como_reserva():
            resultado = await gerar(outra)
    except Exception as erro:
        da_outra = _na_origem(erro, _FALHAS_DA_IA)
        if da_outra is None:
            raise
        duas_fora = por_que_esta_fora(erro) and disjuntor_ia.esta_suspensa(ia)
        if duas_fora and disjuntor_ia.espera_a_retomada():
            # O lote espera o "Retomar" da sua, como sem a troca (RN-52).
            return await gerar(ia), ia
        raise NenhumaIaAtendeu(
            f"{NOME_NA_TELA[ia]}: {detalhe} {NOME_NA_TELA[outra]}: {da_outra}",
            causa=causa_da_falha.descrever(da_outra).causa,
        ) from erro
    _trocas[Troca(ia, outra, motivo, etapa)] += 1
    return resultado, outra
