"""Wrapper sobre o CLI do Google Antigravity (`agy -p`) — o provider "Gemini".

Espelha `claude_cli_client`: gera texto/JSON delegando a um subprocess do binário
OFICIAL `agy`, com o prompt pela entrada padrão. WHY CLI e não a API do Gemini:
usa o login Google e a cota da assinatura do Antigravity, sem API key — o mesmo
papel que o `claude -p` cumpre para a assinatura do Claude.

Protocolo medido em 15/09/2026 (agy 1.2.3):
- `-p=` + `--input-format stream-json` + `--output-format stream-json`: o prompt
  segue como UMA mensagem NDJSON no stdin. O argv do Windows corta em ~32k chars,
  e a análise da live passa de 200k (um prompt de 203k chars foi aceito).
- A resposta é NDJSON; o evento `result` traz `status`, `response`,
  `duration_seconds` e `usage` (`input_tokens`/`output_tokens`).
- Cada chamada gasta ~37k tokens fixos da cota (prompt de sistema do agente)
  antes do nosso conteúdo. Não serve para chamadas minúsculas e frequentes.
- O `-p` nega as ferramentas que pedem aprovação — por isso NUNCA passar
  `--dangerously-skip-permissions`. Roda numa pasta vazia para o agente não
  enxergar o repositório.

Termos do Antigravity: usar o OAuth dele em ferramenta de terceiros dá banimento.
Aqui só executamos o binário oficial; nunca extrair token nem falar direto com
o backend do Google.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

from app.config import settings
from app.core.por_loop import PorLoop
from app.infrastructure import causa_da_falha, claude_cli_client, disjuntor_ia
from app.infrastructure.chamada_de_ia import Conferencia, LlmCallContext, Resposta, conduzir
from app.infrastructure.prazos_da_ia import prazo_da_chamada
from app.infrastructure.tentativas_do_cli import tentar_ate_conseguir

# Depois de matar a árvore, quanto esperar o pipe do processo morto fechar.
_ESPERA_PARA_DRENAR_S = 15
# Depois do `result`, a chance de o agy sair sozinho antes de morrer pelo PID.
_ESPERA_PARA_SAIR_SOZINHO_S = 2
# Listar os modelos é uma consulta curta ao CLI.
_TIMEOUT_DA_LISTA_DE_MODELOS_S = 60

logger = logging.getLogger(__name__)


class AntigravityCliError(causa_da_falha.ErroDoCli):
    """Falha ao invocar o `agy`. `transient=True` marca falhas que valem retry."""


class AntigravitySuspenso(disjuntor_ia.IaSuspensa, AntigravityCliError):
    """O disjuntor do Gemini está aberto (RN-52)."""


# Variáveis que desviariam o `agy` da assinatura para a API paga do Gemini. É a
# mesma armadilha que o Claude já teve com ANTHROPIC_API_KEY: a chave existe no
# ambiente por outro motivo (aqui, a geração de imagem da capa) e vaza para o CLI.
_ENV_FORCA_API = (
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "GOOGLE_GENAI_USE_VERTEXAI",
    "GOOGLE_CLOUD_PROJECT",
)

# Desde a 1.4.x o login devolve um código para colar no próprio `agy`. O código é
# do CLI: o CutCut não o recebe nem o guarda (ver os termos no topo).
_MSG_LOGIN = (
    "O Antigravity CLI não está logado nesta máquina. Abra um terminal, rode `agy`, "
    "entre no navegador com a conta Google da assinatura e cole o código gerado de "
    "volta no terminal, não no CutCut. Depois, tente de novo."
)

# A frase muda entre versões: 1.2.3 dizia a primeira; 1.4.9, a segunda.
_FRASES_SEM_LOGIN = ("authentication required", "not logged into antigravity")

# Folga do timeout do processo sobre o `--print-timeout`: o `agy` deve estourar
# primeiro e explicar o motivo no evento `result`, antes de o matarmos às cegas.
_FOLGA_PROCESSO_SEG = 30.0


def _resolver_binario() -> str:
    """Caminho do `agy`: override por settings, PATH, ou o local do instalador."""
    if settings.agy_cli_path:
        return settings.agy_cli_path
    encontrado = shutil.which("agy")
    if encontrado:
        return encontrado
    # O instalador grava no PATH do USUÁRIO; um backend aberto antes da
    # instalação herda o PATH antigo e não acharia o binário.
    padrao = Path(os.environ.get("LOCALAPPDATA", "")) / "agy" / "bin" / "agy.exe"
    if padrao.is_file():
        return str(padrao)
    raise AntigravityCliError(
        "Binário 'agy' não encontrado. Instale o Antigravity CLI ou defina AGY_CLI_PATH no .env.",
        causa=causa_da_falha.CONFIGURACAO,
    )


def _montar_argv(model: str, timeout: float) -> list[str]:
    """Só flags no argv — o conteúdo do prompt vai inteiro pelo stdin."""
    return [
        _resolver_binario(),
        "-p=",
        "--input-format",
        "stream-json",
        "--output-format",
        "stream-json",
        "--model",
        model,
        "--disable-slash-commands",
        "--print-timeout",
        f"{int(timeout)}s",
    ]


def _mensagem_stdin(prompt: str) -> bytes:
    mensagem = {"event": "user", "message": {"content": prompt}}
    return (json.dumps(mensagem, ensure_ascii=False) + "\n").encode("utf-8")


def _subprocess_env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if k not in _ENV_FORCA_API}


def _cwd() -> str:
    pasta = Path(tempfile.gettempdir()) / "cortador-agy"
    pasta.mkdir(exist_ok=True)
    return str(pasta)


def _evento_result(stdout: str) -> dict | None:
    """O payload do último evento `result` do NDJSON, ou None se não houver."""
    resultado = None
    for linha in stdout.splitlines():
        try:
            evento = json.loads(linha)
        except json.JSONDecodeError:
            continue
        if isinstance(evento, dict) and evento.get("event") == "result":
            resultado = evento.get("result")
    return resultado if isinstance(resultado, dict) else None


def _pede_login(texto: str) -> bool:
    minusculo = (texto or "").lower()
    return any(frase in minusculo for frase in _FRASES_SEM_LOGIN)


def _encerrar(proc: subprocess.Popen, *, respondeu: bool) -> None:
    """Dá ao agy que respondeu uma chance de sair sozinho; o resto morre pelo PID."""
    if respondeu and proc.poll() is None:
        try:
            proc.wait(timeout=_ESPERA_PARA_SAIR_SOZINHO_S)
        except subprocess.TimeoutExpired:
            pass
    if proc.poll() is None:
        claude_cli_client._matar_arvore(proc)


def _conversar(proc: subprocess.Popen, prompt: str, limite: float) -> tuple[str, str]:
    """Manda o prompt e lê o NDJSON até o evento `result` ou o fim do stdout.

    WHY não `communicate()` (D-953): o agy 1.3.x responde e continua vivo por
    10-15 min em polling de segundo plano. Esperar o processo sair descartava a
    resposta pronta no timeout e prendia o semáforo da fila do Gemini. O
    `result` é o fim da conversa; o que sobra do processo morre pelo PID.
    """
    entrada, saida, saida_de_erro = proc.stdin, proc.stdout, proc.stderr
    if entrada is None or saida is None or saida_de_erro is None:
        raise AntigravityCliError("O agy foi aberto sem os pipes de entrada e saída.")
    linhas: list[str] = []
    erros: list[bytes] = []
    terminou = threading.Event()

    def _ler_stdout() -> None:
        for bruta in saida:
            linhas.append(bruta.decode("utf-8", errors="replace"))
            if _evento_result(linhas[-1]) is not None:
                break
        terminou.set()

    def _escrever_stdin() -> None:
        try:
            entrada.write(_mensagem_stdin(prompt))
            entrada.close()
        except OSError:
            pass  # o processo morreu antes de ler o prompt; o stderr conta o porquê

    # WHY a escrita também numa thread (D-954): prompt maior que o buffer do
    # pipe bloqueia até o agy ler. Se ele travar sem ler, a escrita na thread
    # chamadora furava o `limite`; assim o timeout vale para tudo, e `_encerrar`
    # mata a árvore, o que quebra a escrita presa com OSError.
    canais = [
        threading.Thread(target=_ler_stdout, daemon=True),
        threading.Thread(target=lambda: erros.append(saida_de_erro.read()), daemon=True),
        threading.Thread(target=_escrever_stdin, daemon=True),
    ]
    for canal in canais:
        canal.start()

    respondeu = terminou.wait(limite)
    _encerrar(proc, respondeu=respondeu)
    for canal in canais:
        canal.join(_ESPERA_PARA_DRENAR_S)
    if not respondeu:
        raise subprocess.TimeoutExpired(proc.args, limite, stderr=b"".join(erros))
    return "".join(linhas), b"".join(erros).decode("utf-8", errors="replace").strip()


def _erro_da_saida(
    resultado: dict | None, stdout: str, stderr: str, codigo_saida: int | None
) -> AntigravityCliError:
    """O erro que a saída do agy conta: falta de login, saída sem `result` ou status ruim."""
    if resultado is None:
        dito = f"{stderr}\n{stdout}"
        mensagem = (
            f"Antigravity CLI saiu com código {codigo_saida} sem resultado. "
            f"stderr: {causa_da_falha.sem_segredos(stderr)[:500] or '<vazio>'}"
        )
        causa, transient = causa_da_falha.CODIGO_DE_SAIDA, True
        stderr = causa_da_falha.fim_das_saidas(stderr, stdout)
    else:
        status = resultado.get("status")
        dito = str(resultado.get("error") or stderr or "")
        mensagem = (
            f"Antigravity CLI terminou com status {status}: "
            f"{causa_da_falha.sem_segredos(dito)[:300]}"
        )
        causa, transient = causa_da_falha.ERRO_DO_MODELO, status == "ERROR"
    if _pede_login(dito):
        mensagem, causa, transient = _MSG_LOGIN, causa_da_falha.SEM_LOGIN, False
    return AntigravityCliError(
        mensagem, transient=transient, causa=causa, codigo_saida=codigo_saida, stderr=stderr
    )


def _run_sync(prompt: str, *, model: str, timeout: float) -> dict:
    """Executa o `agy -p` (bloqueante) e devolve o payload do evento `result`.

    Bloqueante e numa thread pelo mesmo motivo do `claude_cli_client`: o event
    loop do uvicorn no Windows não suporta subprocess assíncrono.
    """
    logger.info(
        "[AgyCLI] iniciando modelo=%s prompt=%d chars timeout=%ss", model, len(prompt), timeout
    )
    argv = _montar_argv(model, timeout)
    try:
        proc = subprocess.Popen(
            argv,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=_cwd(),
            env=_subprocess_env(),
        )
    except OSError as exc:
        raise AntigravityCliError(
            causa_da_falha.nao_abriu(argv[0], exc), causa=causa_da_falha.CONFIGURACAO
        ) from exc
    try:
        stdout, stderr = _conversar(proc, prompt, timeout + _FOLGA_PROCESSO_SEG)
    except subprocess.TimeoutExpired as exc:
        raise AntigravityCliError(
            f"Antigravity CLI excedeu o timeout de {timeout}s.",
            causa=causa_da_falha.TIMEOUT,
            stderr=exc.stderr,
        ) from exc

    resultado = _evento_result(stdout)

    if resultado is None or resultado.get("status") != "SUCCESS":
        raise _erro_da_saida(resultado, stdout, stderr, proc.returncode)

    logger.info(
        "[AgyCLI] ok (%.1fs, tokens in=%s out=%s)",
        float(resultado.get("duration_seconds") or 0.0),
        (resultado.get("usage") or {}).get("input_tokens"),
        (resultado.get("usage") or {}).get("output_tokens"),
    )
    return resultado


# Um semáforo por event loop, como o gate do Claude (D-700).
_semaforos: PorLoop[asyncio.Semaphore] = PorLoop(
    lambda: asyncio.Semaphore(max(1, settings.agy_cli_max_concurrent))
)


def _semaforo() -> asyncio.Semaphore:
    return _semaforos.obter()


async def _run(
    prompt: str, *, model: str, timeout: float, chamada: disjuntor_ia.Chamada | None = None
) -> dict:
    return await tentar_ate_conseguir(
        lambda: asyncio.to_thread(_run_sync, prompt, model=model, timeout=timeout),
        vaga=_semaforo,
        chamada=chamada or _nova_chamada(None),
        tentativas=settings.agy_cli_retries + 1,
        prazo=timeout,
        espera=claude_cli_client._backoff,
    )


def _nova_chamada(etapa: str | None) -> disjuntor_ia.Chamada:
    return disjuntor_ia.nova_chamada("gemini", etapa=etapa, recusa=AntigravitySuspenso)


def _envelope_telemetria(resultado: dict) -> dict:
    """Traduz o `result` do agy para o formato que a telemetria do Claude lê."""
    duracao = resultado.get("duration_seconds")
    return {
        "usage": resultado.get("usage"),
        "duration_ms": float(duracao) * 1000.0 if duracao is not None else None,
        # A assinatura não cobra por chamada; o custo em dólar não se aplica.
        "total_cost_usd": None,
    }


async def generate_text(
    prompt: str,
    *,
    model: str,
    expertise: str | None = None,
    timeout: float | None = None,
    contexto: LlmCallContext | None = None,
    conferir: Conferencia | None = None,
) -> str:
    """Gera texto livre. `expertise` (corpo da skill) vai à frente do prompt."""
    entrada = f"{expertise}\n\n{prompt}" if expertise else prompt
    etapa = contexto.etapa if contexto else None
    limite = prazo_da_chamada(entrada, etapa=etapa, pedido=timeout, padrao=settings.agy_cli_timeout)

    chamada = _nova_chamada(etapa)

    async def _executar() -> Resposta:
        resultado = await _run(entrada, model=model, timeout=limite, chamada=chamada)
        texto = str(resultado.get("response") or "").strip()
        return Resposta(texto, _envelope_telemetria(resultado))

    return await conduzir(
        _executar,
        prompt=entrada,
        model=model,
        skill=None,
        contexto=contexto,
        registrar=claude_cli_client._registrar_telemetria,
        conferir=conferir,
        chamada=chamada,
    )


async def generate_json(
    prompt: str,
    *,
    model: str,
    expertise: str | None = None,
    timeout: float | None = None,
    contexto: LlmCallContext | None = None,
) -> dict:
    """Gera JSON; tolera a resposta embrulhada em ```json (o modelo costuma fazer)."""
    texto = await generate_text(
        prompt,
        model=model,
        expertise=expertise,
        timeout=timeout,
        contexto=contexto,
        conferir=claude_cli_client._extract_json,
    )
    return claude_cli_client._extract_json(texto)


def listar_modelos() -> list[tuple[str, str]]:
    """Os modelos que o `agy` desta máquina oferece, como (id, nome).

    Lista vazia quando o CLI não está instalado ou logado: a tela de skills
    continua aceitando o id digitado à mão.
    """
    try:
        proc = subprocess.run(
            [_resolver_binario(), "models"],
            capture_output=True,
            timeout=_TIMEOUT_DA_LISTA_DE_MODELOS_S,
            env=_subprocess_env(),
            cwd=_cwd(),
            check=False,
        )
    except (AntigravityCliError, OSError, subprocess.TimeoutExpired) as exc:
        logger.warning("[AgyCLI] não foi possível listar os modelos: %s", exc)
        return []
    if proc.returncode != 0:
        return []
    modelos: list[tuple[str, str]] = []
    for linha in proc.stdout.decode("utf-8", errors="replace").splitlines():
        partes = linha.strip().split(maxsplit=1)
        if partes:
            modelos.append((partes[0], partes[1].strip() if len(partes) > 1 else partes[0]))
    return modelos
