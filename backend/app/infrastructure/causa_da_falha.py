"""Por que uma chamada de IA falhou, num formato que se grava e se lê (#578).

O `llm_calls` guardava só o nome da exceção: "ClaudeCliError" não separa um timeout
de um login vencido. Aqui a falha vira quatro campos: a causa (categoria, para contar),
a mensagem (para ler), o código de saída e o fim do stderr do CLI.

O stderr e as mensagens vêm de um programa de terceiros e vão para o banco, a fila e o
log. Por isso todo texto passa por `sem_segredos` ANTES de ser cortado: um token
partido ao meio perde o prefixo que o denuncia.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass

from app.config import settings
from app.domain.compartilhado.erros import ConfiguracaoAusente, ServicoExternoFalhou

TIMEOUT = "timeout"
CODIGO_DE_SAIDA = "codigo_de_saida"
ERRO_DO_MODELO = "erro_do_modelo"
LIMITE_DA_ASSINATURA = "limite_da_assinatura"
SEM_LOGIN = "sem_login"
RESPOSTA_INVALIDA = "resposta_invalida"
CONFIGURACAO = "configuracao"
ERRO_DO_SERVICO = "erro_do_servico"
INESPERADA = "inesperada"

# O motivo costuma estar nas últimas linhas; o começo é cabeçalho e progresso.
_FIM_DO_STDERR_CHARS = 2000
_MENSAGEM_CHARS = 1000
_SAIDA_NORMAL = "\n[saída normal]\n"

OCULTO = "[oculto]"

# Começa na palavra, sem prefixo livre: `[\w-]*` antes dela varreria o texto em tempo
# quadrático, e o stderr não tem tamanho máximo.
_NOME_DE_SEGREDO = r"(?:token|secret|segredo|senha|password|passwd|api[_-]?key|session[_-]?key|credential)[\w-]{0,40}"
_PADROES_DE_SEGREDO: tuple[tuple[re.Pattern[str], str], ...] = (
    # A query de uma URL de login leva código e estado do OAuth; o endereço basta.
    (re.compile(r"(https?://[^\s?\"']+)\?[^\s\"']+"), rf"\1?{OCULTO}"),
    (re.compile(r"(://)[^\s/@:]+:[^\s/@]+@"), rf"\1{OCULTO}@"),
    (
        re.compile(r"((?:authorization|cookie)[\"']?\s*[:=]\s*[\"']?)[^\r\n\"']+", re.IGNORECASE),
        rf"\1{OCULTO}",
    ),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END|\Z)", re.DOTALL), OCULTO),
    (re.compile(r"\b(bearer|basic)\s+[\w.~+/=-]{8,}", re.IGNORECASE), rf"\1 {OCULTO}"),
    # O JSON escapado dentro de outro JSON: `\\"nome\\": \\"valor\\"`.
    (
        re.compile(rf"({_NOME_DE_SEGREDO}\\+[\"']\s*:\s*\\+[\"'])[^\\\"'\r\n]+", re.IGNORECASE),
        rf"\1{OCULTO}",
    ),
    # Separado só por espaço (`--token valor`, `x-api-key valor`): exige valor comprido e
    # com número, para não apagar a frase que explica o erro ("token expired").
    (
        re.compile(rf"({_NOME_DE_SEGREDO}\s+[\"']?)(?=[^\s\"']*\d)[^\s\"']{{12,}}", re.IGNORECASE),
        rf"\1{OCULTO}",
    ),
    # `nome: valor`, `NOME=valor` e `"nome": "valor"`; número solto é contagem de tokens.
    (
        re.compile(
            rf"({_NOME_DE_SEGREDO}[\"']?\s*[:=]\s*)(?!\d{{1,9}}\b)(?:\"[^\"\r\n]*\"|'[^'\r\n]*'|[^\s,;&}}\"']+)",
            re.IGNORECASE,
        ),
        rf"\1{OCULTO}",
    ),
    # Formatos que se reconhecem sozinhos: Anthropic/OpenAI, Google, GitHub e JWT.
    (re.compile(r"\bsk-[\w-]{8,}"), OCULTO),
    (re.compile(r"\bya29\.[\w.-]+"), OCULTO),
    (re.compile(r"\bAIza[\w-]{20,}"), OCULTO),
    (re.compile(r"\b[14]//[\w-]{20,}"), OCULTO),
    (re.compile(r"\b(?:gh[pousr]_|github_pat_)\w{16,}"), OCULTO),
    (re.compile(r"\beyJ[\w-]{8,}\.[\w-]+(?:\.[\w-]*)?"), OCULTO),
    # O e-mail da conta. O fim em letras poupa a versão de um pacote (`claude-code@2.1.330`).
    # Uma busca por palavra (`(?<!` e `++`): recomeçar a cada letra pesava na saída enorme.
    (re.compile(r"(?<![\w.+-])[\w.+-]++(?:@|%40)(?:[\w-]{1,63}\.){1,5}[A-Za-z]{2,}"), OCULTO),
)
_PARECE_SEGREDO = re.compile(
    r"token|secret|senha|password|api_?key|auth_|credential", re.IGNORECASE
)
# Valor curto demais ("true", "8000") apareceria por acaso no texto.
_SEGREDO_MINIMO_CHARS = 8


def _segredos_conhecidos() -> list[str]:
    """Os segredos desta instalação, pelo valor: não dependem de ter formato conhecido."""
    fontes = {**os.environ, **settings.model_dump()}
    valores = {
        valor.strip()
        for nome, valor in fontes.items()
        if isinstance(valor, str) and _PARECE_SEGREDO.search(nome)
    }
    # Do maior para o menor: um segredo pode conter outro.
    return sorted((v for v in valores if len(v) >= _SEGREDO_MINIMO_CHARS), key=len, reverse=True)


def sem_segredos(texto: str) -> str:
    """O texto com chaves, tokens, senhas, e-mails e query de URL trocados por `[oculto]`."""
    for valor in _segredos_conhecidos():
        texto = texto.replace(valor, OCULTO)
    for padrao, troca in _PADROES_DE_SEGREDO:
        texto = padrao.sub(troca, texto)
    return texto


def fim_do_stderr(stderr: str | bytes | None) -> str | None:
    """As últimas linhas do stderr, sem segredo; None quando o CLI não disse nada."""
    if isinstance(stderr, bytes):
        stderr = stderr.decode("utf-8", errors="replace")
    limpo = sem_segredos(stderr or "").strip()
    return limpo[-_FIM_DO_STDERR_CHARS:] or None


def fim_das_saidas(stderr: str, stdout: str) -> str:
    """O fim do stderr e o da saída normal, que às vezes é a única a trazer o motivo.

    Cabe no limite do stderr: com as duas, cada uma fica com metade. Filtra antes de cortar.
    """
    erro, normal = sem_segredos(stderr).strip(), sem_segredos(stdout).strip()
    if not erro or not normal:
        return erro or normal
    metade = (_FIM_DO_STDERR_CHARS - len(_SAIDA_NORMAL)) // 2
    return f"{erro[-metade:]}{_SAIDA_NORMAL}{normal[-metade:]}"


class ErroDoCli(RuntimeError):
    """Falha ao invocar um CLI de IA, com o que se sabe da causa.

    `transient=True` marca as falhas que valem nova tentativa. A mensagem já nasce sem
    segredo, porque daqui ela segue para o log, a fila e o banco.
    """

    def __init__(
        self,
        message: str,
        *,
        transient: bool = False,
        causa: str = INESPERADA,
        codigo_saida: int | None = None,
        stderr: str | bytes | None = None,
    ):
        super().__init__(sem_segredos(message))
        self.transient = transient
        self.causa = causa
        self.codigo_saida = codigo_saida
        self.stderr = fim_do_stderr(stderr)


def nao_abriu(programa: str, erro: OSError) -> str:
    """A mensagem do CLI que não abriu: o Windows não diz qual arquivo faltou."""
    return f"Não consegui abrir o CLI de IA ({programa}): {erro}"


@dataclass(frozen=True)
class Falha:
    """A falha como o `llm_calls` a guarda."""

    causa: str
    mensagem: str
    codigo_saida: int | None = None
    stderr: str | None = None


def _causa_de(erro: BaseException) -> str:
    if isinstance(erro, ErroDoCli):
        return erro.causa
    # A API embrulha o estouro de tempo num erro de domínio; a origem segue no `__cause__`.
    if isinstance(erro, TimeoutError) or isinstance(erro.__cause__, TimeoutError):
        return TIMEOUT
    if isinstance(erro, ConfiguracaoAusente):
        return CONFIGURACAO
    if isinstance(erro, ServicoExternoFalhou):
        return ERRO_DO_SERVICO
    # `RespostaSemJson` e o array no topo: a IA respondeu, mas não o que se pediu.
    if isinstance(erro, ValueError):
        return RESPOSTA_INVALIDA
    return INESPERADA


def descrever(erro: BaseException) -> Falha:
    """A falha pronta para gravar. Nunca devolve mensagem vazia."""
    mensagem = sem_segredos(str(erro)).strip() or type(erro).__name__
    return Falha(
        causa=_causa_de(erro),
        mensagem=mensagem[:_MENSAGEM_CHARS],
        codigo_saida=getattr(erro, "codigo_saida", None),
        stderr=getattr(erro, "stderr", None),
    )
