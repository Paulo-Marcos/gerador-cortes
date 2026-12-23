"""Por que o robô de publicação parou: a categoria e a mensagem que se guardam (RN-55).

A causa mora na cadeia de `__cause__`, e não na exceção de fora. Quando o Chrome não
abre, quem chega aqui é um `ContaIlegivel` (a conferência da conta roda primeiro), a
mesma classe de quando falta login; só a origem separa os dois.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

from app.domain.publicacao.conta_do_destino import ContaDivergente, ContaIlegivel
from app.domain.publicacao.erro_do_robo import CategoriaDoErro, categoria_do_passo
from app.infrastructure.causa_da_falha import sem_segredos
from app.infrastructure.instagram_graph import FALHAS_DA_API
from app.services.falhas_do_navegador import FALHAS_AO_ABRIR, PlaywrightAusente

# O Playwright é opcional e não se importa aqui: a janela fechada no meio do roteiro
# se reconhece pelo nome da classe.
_JANELA_FECHADA = "TargetClosedError"

# As pastas de um caminho do Windows (`C:\\Users\\...\\`) ou de rede (`\\\\servidor\\...\\`):
# trazem o usuário e o perfil do navegador. O nome do arquivo fica, porque é ele que
# explica o erro.
_PASTA = r"(?:(?![A-Za-z]:[\\/])[^\\/:*?\"<>|\r\n])+[\\/]+"
_PASTAS = re.compile(
    rf"(?<![A-Za-z])[A-Za-z]:[\\/]+(?:{_PASTA})*|(?<![\\/\w:])\\{{2,}}(?:{_PASTA})+"
)


def _cadeia(erro: BaseException) -> Iterator[BaseException]:
    atual: BaseException | None = erro
    while atual is not None:
        yield atual
        atual = atual.__cause__


def _passo(erro: BaseException) -> str:
    """O passo em que o roteiro parou; vazio quando não foi o roteiro."""
    return str(getattr(erro, "passo", ""))


def classificar(erro: BaseException) -> CategoriaDoErro:
    """Em que categoria este erro conta. Nunca falha: o desconhecido é "outro"."""
    cadeia = list(_cadeia(erro))
    if any(
        isinstance(e, (*FALHAS_AO_ABRIR, PlaywrightAusente)) or type(e).__name__ == _JANELA_FECHADA
        for e in cadeia
    ):
        return CategoriaDoErro.NAVEGADOR
    if any(isinstance(e, FALHAS_DA_API) for e in cadeia):
        return CategoriaDoErro.API
    if isinstance(erro, (ContaDivergente, ContaIlegivel)):
        return CategoriaDoErro.LOGIN
    return categoria_do_passo(_passo(erro), getattr(erro, "detalhe", ""))


def nao_abriu_o_navegador(erro: BaseException) -> bool:
    """O Chrome nem chegou a abrir: nada foi enviado, e tentar de novo é seguro (RN-55).

    Vale só antes do primeiro passo do roteiro. Daí em diante pode haver vídeo na rede,
    e repetir publicaria duas vezes, qualquer que seja a origem da falha.
    """
    return _passo(erro) in ("", "abrir") and any(
        isinstance(e, FALHAS_AO_ABRIR) for e in _cadeia(erro)
    )


def _pasta_do_usuario() -> str:
    return str(Path.home())


def _esconder_a_pasta_do_usuario(texto: str) -> str:
    """O caminho que PARA nela termina no nome da pessoa, que as `_PASTAS` deixariam."""
    partes = [re.escape(parte) for parte in re.split(r"[\\/]+", _pasta_do_usuario()) if parte]
    if not partes[1:]:  # sem nome de pessoa no caminho (`/root`, no Linux)
        return texto
    caminho = r"[\\/]+".join(partes)
    return re.sub(
        rf"(?<!\w)[\\/]*{caminho}(?![\\/\w])", "[pasta do usuário]", texto, flags=re.IGNORECASE
    )


def limpar_mensagem(texto: str) -> str:
    """O texto original, sem segredo e sem as pastas do operador."""
    return _PASTAS.sub("", _esconder_a_pasta_do_usuario(sem_segredos(texto))).strip()


def mensagem_do_erro(erro: BaseException) -> str:
    """A mensagem que se guarda e vai ao log. Nunca vazia: há exceção sem texto."""
    return limpar_mensagem(str(erro)) or type(erro).__name__


def mensagem_para_a_tela(erro: BaseException) -> str:
    """A mensagem do item do lote: sem segredo, com o caminho inteiro do arquivo.

    A tela é do operador, no computador dele: sem as pastas ele não acha o arquivo.
    """
    return sem_segredos(str(erro)).strip() or type(erro).__name__
