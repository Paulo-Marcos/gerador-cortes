"""Wrapper thin sobre o Claude Code CLI (`claude -p`).

Gera texto/JSON delegando a um subprocess assíncrono do binário `claude`,
no mesmo padrão de I/O usado para ffmpeg/yt-dlp. Espelha a interface de
`gemini_client` (generate_json / generate_text) para encaixar nas costuras
`montar_prompt*` / `importar_*` que já existem nos serviços.

WHY CLI e não API: usa a assinatura local do Claude (sem API key, sem custo
por token). Limite consciente: o binário `claude` não existe no container
Docker — este provider só funciona no fluxo LOCAL (dev.ps1 / backend nativo).

Envelope retornado por `--output-format json` (campos usados):
    {"is_error": bool, "result": "<texto do modelo>", "total_cost_usd": float,
     "duration_ms": int, ...}
O `result` pode vir embrulhado em ```json ... ``` — `_extract_json` resolve.
"""

import asyncio
import json
import logging
import os
import random
import shutil
import subprocess
import tempfile
from contextlib import asynccontextmanager

from app.config import settings
from app.core.por_loop import PorLoop
from app.infrastructure import causa_da_falha, processos_em_voo
from app.infrastructure.chamada_de_ia import Conferencia, Resposta, conduzir
from app.infrastructure.chamada_de_ia import LlmCallContext as LlmCallContext
from app.infrastructure.chamada_de_ia import registrar_telemetria as _registrar_telemetria
from app.infrastructure.claude_cli_erros import ClaudeCliError, erro_do_envelope
from app.infrastructure.claude_cli_erros import LimiteDoClaude as LimiteDoClaude
from app.infrastructure.json_da_ia import RespostaSemJson
from app.infrastructure.json_da_ia import extract_json as _extract_json

# Depois de matar a árvore, quanto esperar o pipe do processo morto fechar.
_ESPERA_PARA_DRENAR_S = 15

# A geração é uma pergunta e uma resposta: sem ferramentas, não há segundo turno.
_UM_TURNO = 1

logger = logging.getLogger(__name__)


class _GateClaudeCli:
    """Limita chamadas `claude -p` simultâneas, com PRECEDÊNCIA para o interativo.

    Só limitar não basta. Com `CLAUDE_CLI_MAX_CONCURRENT=1` a fila é FIFO, e uma
    varredura de ranking despeja o lote inteiro de uma vez: medido em 29/08,
    `_avaliar_sentimentos_em_paralelo` fez `asyncio.gather` de 25 chamadas no
    mesmo segundo (02:24:03) e mais 27 às 02:30:26, levando a fila a 65 chamadas
    contra 6 nos dias anteriores. Quem clicava no editor entrava ATRÁS de tudo
    isso, e a mediana de espera do dia foi de ~200s para 1383s.

    Aqui o trabalho de fundo cede a vez: só entra quando não há ninguém
    interativo esperando. Não há starvation do fundo — o interativo decrementa a
    fila ao ENTRAR em voo, não ao terminar, então cada interativo atendido
    reabre a passagem.
    """

    def __init__(self, limite: int):
        self._limite = max(1, limite)
        self._em_voo = 0
        self._interativos_na_fila = 0
        self._condicao = asyncio.Condition()

    @asynccontextmanager
    async def adquirir(self, *, background: bool = False):
        async with self._condicao:
            if background:
                await self._condicao.wait_for(
                    lambda: self._em_voo < self._limite and self._interativos_na_fila == 0
                )
            else:
                self._interativos_na_fila += 1
                try:
                    await self._condicao.wait_for(lambda: self._em_voo < self._limite)
                finally:
                    self._interativos_na_fila -= 1
                    self._condicao.notify_all()
            self._em_voo += 1
        try:
            yield
        finally:
            async with self._condicao:
                self._em_voo -= 1
                self._condicao.notify_all()


# Um gate por event loop (D-700): a condição do asyncio se prende ao loop.
_gates: PorLoop[_GateClaudeCli] = PorLoop(
    lambda: _GateClaudeCli(settings.claude_cli_max_concurrent)
)


def _get_gate() -> _GateClaudeCli:
    return _gates.obter()


def _resolver_binario() -> str:
    """Resolve o caminho do binário `claude`. Override por settings ou PATH."""
    if settings.claude_cli_path:
        return settings.claude_cli_path
    encontrado = shutil.which("claude")
    if not encontrado:
        raise ClaudeCliError(
            "Binário 'claude' não encontrado no PATH. Instale o Claude Code "
            "ou defina CLAUDE_CLI_PATH no .env. (Provider Claude só roda local.)",
            causa=causa_da_falha.CONFIGURACAO,
        )
    return encontrado


# Folga de timeout por tamanho de prompt.
#
# O timeout era FIXO para prompts que vão de 3k (sentimento) a 389k chars
# (cortador). Medição de 29/08 no prompt real de `trechos-expert` (19.870
# chars): 137,8s de relógio com a máquina ociosa — 105,1s de API e 32,7s de
# overhead do CLI. O teto era 300s, ou seja, 2,2x o tempo ocioso. Como render
# concorrente e acúmulo térmico já custam +50% ou mais (E-023), a margem sumia
# e a chamada morria por timeout mesmo sendo saudável: no histórico o p90 de
# `trechos-expert` (605s) esta ACIMA do teto de 300s.
#
# `_SEG_POR_MIL_CHARS` sai dessa medição com folga de ~3x: 20k chars pedem
# ~450s. O teto evita que um prompt gigante deixe uma trava real pendurada
# por tempo indefinido.
_SEG_POR_MIL_CHARS = 7.5
_TETO_TIMEOUT_SEG = 1800.0


def _timeout_para_prompt(prompt: str, base: float) -> float:
    """Timeout proporcional ao tamanho do prompt, nunca abaixo do configurado."""
    proporcional = base + (len(prompt) / 1000.0) * _SEG_POR_MIL_CHARS
    return min(max(base, proporcional), _TETO_TIMEOUT_SEG)


def _montar_argv(model: str, max_turns: int) -> list[str]:
    """Monta o argv do subprocess.

    No Windows o binário resolvido costuma ser `claude.cmd`, que o CreateProcess
    não executa direto — por isso delegamos a `cmd /c claude ...`. Em POSIX
    invocamos o binário diretamente. Nada de conteúdo do usuário vai no argv
    (só flags): o prompt inteiro segue via stdin, evitando limites e quoting.
    """
    flags = [
        "-p",
        "--output-format",
        "json",
        "--model",
        model,
        "--max-turns",
        str(max_turns),
        # WHY --tools "": geração é single-shot puro. Sem isso o modelo pode
        # tentar usar uma ferramenta (turno extra) e estourar o max-turns →
        # subtype "error_during_execution". Sem ferramentas, responde direto.
        "--tools",
        "",
        # WHY --strict-mcp-config: rodando na raiz do projeto (skill_mode), o CLI
        # tentaria subir servidores MCP do ambiente, que penduram em modo -p.
        # Não usamos MCP na geração → ignora todos e evita travas de minutos.
        "--strict-mcp-config",
    ]
    if os.name == "nt":
        return ["cmd", "/c", "claude", *flags]
    return [_resolver_binario(), *flags]


def _cwd(skill_mode: bool) -> str:
    """cwd da invocação.

    skill_mode=True → raiz do projeto, para o `/skill` ser DESCOBERTO em
    `.claude/skills`. Senão → temp (não herda o CLAUDE.md do projeto).
    """
    if skill_mode:
        # skills_dir = <proj>/.claude/skills → sobe 2 níveis = raiz do projeto.
        return os.path.dirname(os.path.dirname(settings.skills_dir))
    return settings.claude_cli_cwd or tempfile.gettempdir()


# Variáveis de ambiente que FORÇAM o CLI ao modo API (cobrança por crédito) ou a
# um provedor externo, em vez da assinatura local. Podem estar presentes por
# outros motivos (ex.: o setup do ai-memory exporta ANTHROPIC_BASE_URL) e
# VAZARIAM para o `claude -p` via os.environ — fazendo a geração cobrar de uma
# conta de API (sintoma: "Credit balance is too low"). Removidas do subprocess
# para garantir o uso da assinatura local (ver docstring do módulo).
_ENV_FORCA_API = (
    "ANTHROPIC_BASE_URL",
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "ANTHROPIC_CUSTOM_HEADERS",
    "CLAUDE_CODE_USE_BEDROCK",
    "CLAUDE_CODE_USE_VERTEX",
)


def _subprocess_env(thinking: int) -> dict[str, str]:
    """Env do `claude -p`: herda o ambiente mas REMOVE as variáveis que forçam o
    modo API/provedor externo, garantindo autenticação pela assinatura local.
    """
    env = {k: v for k, v in os.environ.items() if k not in _ENV_FORCA_API}
    env["MAX_THINKING_TOKENS"] = str(thinking)
    # D-1026: o cwd no temp não basta, o CLI ainda lê o ~/.claude/CLAUDE.md do dono
    # (modo professor) e a IA devolve conversa no lugar do JSON. `--bare` resolveria,
    # mas exige chave de API; esta env corta só os CLAUDE.md e mantém a assinatura.
    env["CLAUDE_CODE_DISABLE_CLAUDE_MDS"] = "1"
    return env


def _matar_arvore(proc: "subprocess.Popen") -> None:
    """Mata a ÁRVORE de processos do `claude -p`.

    WHY: no Windows usamos `cmd /c claude` → cmd spawna `claude` → `node`. Matar
    só o `cmd` (proc.kill) deixa os netos vivos segurando o pipe de stdout, o que
    trava o `communicate` de limpeza e faz o timeout NUNCA voltar de verdade
    (sintoma: 'rodando' por 10-15 min). `taskkill /T` derruba a árvore inteira.
    """
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    else:
        proc.kill()


def _run_sync(
    prompt: str,
    *,
    cancelavel: processos_em_voo.ProcessoCancelavel,
    model: str,
    max_turns: int,
    timeout: float,
    skill_mode: bool = False,
    thinking_tokens: int | None = None,
) -> dict:
    """Executa `claude -p` (bloqueante) com o prompt via stdin → envelope JSON.

    WHY subprocess.run e não asyncio.create_subprocess_exec: no Windows o event
    loop do uvicorn é o SelectorEventLoop, que NÃO suporta subprocess assíncrono
    (NotImplementedError). Rodamos bloqueante e delegamos a uma thread via
    asyncio.to_thread em `_run` — mesmo padrão do gemini_client.
    """
    argv = _montar_argv(model, max_turns)
    # Por padrão 0 (desligado) — extended thinking faz geração com muitas
    # restrições raciocinar por minutos. `thinking_tokens` liga por chamada
    # quando a QUALIDADE compensa a latência (ex.: prompt de thumbnail).
    thinking = (
        thinking_tokens if thinking_tokens is not None else settings.claude_cli_max_thinking_tokens
    )
    logger.info(
        "[ClaudeCLI] iniciando modelo=%s skill_mode=%s prompt=%d chars timeout=%ss thinking=%s",
        model,
        skill_mode,
        len(prompt),
        timeout,
        thinking,
    )

    proc = cancelavel.abrir(
        argv,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        cwd=_cwd(skill_mode),
        env=_subprocess_env(thinking),
    )
    try:
        stdout_b, stderr_b = proc.communicate(input=prompt.encode("utf-8"), timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        # Mata a árvore (cmd→claude→node) — senão o timeout não retorna de fato.
        _matar_arvore(proc)
        stderr_do_morto = None
        try:
            # reap; agora o pipe fecha, e o que o CLI tinha dito até ali se aproveita
            _, stderr_do_morto = proc.communicate(timeout=_ESPERA_PARA_DRENAR_S)
        except Exception:  # noqa: BLE001
            pass
        raise ClaudeCliError(
            f"Claude CLI excedeu o timeout de {timeout}s.",
            causa=causa_da_falha.TIMEOUT,
            stderr=stderr_do_morto,
        ) from exc

    stdout = stdout_b.decode("utf-8", errors="replace").strip()
    stderr = stderr_b.decode("utf-8", errors="replace").strip()

    # O envelope JSON é emitido no stdout quando o TURNO termina; só DEPOIS o CLI
    # roda os hooks de fim de sessão (SessionEnd do plugin codex, ai-memory...).
    # Um hook que estoura seu timeout vira "Hook cancelled" e FAZ o `claude -p`
    # sair com código != 0 — mesmo com o resultado já pronto e válido no stdout.
    # Logo o ENVELOPE, não o exit code, é a fonte de verdade do sucesso da geração.
    envelope = _try_parse_envelope(stdout)

    if envelope is not None and not envelope.get("is_error"):
        if proc.returncode != 0:
            # Geração ok; o exit != 0 veio de um hook de ciclo de vida pós-sessão.
            logger.warning(
                "[ClaudeCLI] exit=%s com envelope de sucesso — ignorando exit code "
                "(hook de sessão cancelado?). stderr: %s",
                proc.returncode,
                causa_da_falha.sem_segredos(stderr)[:200] or "<vazio>",
            )
        logger.info(
            "[ClaudeCLI] ok (duration_ms=%s, custo ~$%.4f)",
            envelope.get("duration_ms"),
            envelope.get("total_cost_usd") or 0.0,
        )
        return envelope

    # Sem resultado utilizável. Diagnóstico mais específico primeiro: erro do
    # modelo (envelope is_error, ex.: 401/overload) > exit code != 0 > não-JSON.
    if envelope is not None and envelope.get("is_error"):
        raise erro_do_envelope(envelope, codigo_saida=proc.returncode, stderr=stderr)

    if proc.returncode != 0:
        dito = causa_da_falha.sem_segredos(stderr)[:500] or "<vazio>"
        raise ClaudeCliError(
            f"Claude CLI saiu com código {proc.returncode}. stderr: {dito}",
            transient=True,
            causa=causa_da_falha.CODIGO_DE_SAIDA,
            codigo_saida=proc.returncode,
            stderr=stderr,
        )

    raise ClaudeCliError(
        f"Resposta do Claude CLI não é JSON: {causa_da_falha.sem_segredos(stdout)[:300]}",
        transient=True,
        causa=causa_da_falha.RESPOSTA_INVALIDA,
        codigo_saida=proc.returncode,
        stderr=stderr,
    )


# Backoff exponencial (com jitter) entre tentativas em erro transitório. Pensado
# sobretudo para o 529 Overloaded da Anthropic: sobrecarga server-side que cede
# esperando um pouco mais a cada tentativa. Backoff linear curto (2s/4s) muitas
# vezes não atravessa o pico; exponencial dá tempo de o servidor respirar.
_BACKOFF_BASE = 2.0  # segundos
_BACKOFF_MAX = 30.0  # teto por espera


def _backoff(tentativa: int) -> float:
    """Espera antes da próxima tentativa: base * 2**tentativa, com teto e jitter.

    O jitter (0..base) evita que chamadas concorrentes sincronizem os retries e
    batam todas no mesmo instante num servidor já sobrecarregado.
    """
    espera = min(_BACKOFF_MAX, _BACKOFF_BASE * (2**tentativa))
    return espera + random.uniform(0.0, _BACKOFF_BASE)


async def _run(
    prompt: str,
    *,
    model: str,
    max_turns: int,
    timeout: float,
    skill_mode: bool = False,
    thinking_tokens: int | None = None,
    background: bool = False,
) -> dict:
    """Roda o subprocess numa thread (o SelectorEventLoop do uvicorn no Windows não o
    suporta), com o gate dando precedência ao interativo, retry com backoff exponencial em
    erros transitórios (overload/529) e, ao cancelar a espera, a morte do processo (D-1045).
    """
    if not settings.claude_cli_enabled:
        raise ClaudeCliError(
            "Provider Claude desabilitado (CLAUDE_CLI_ENABLED=false).",
            causa=causa_da_falha.CONFIGURACAO,
        )

    tentativas = max(1, settings.claude_cli_retries + 1)
    ultimo_erro: ClaudeCliError | None = None
    for tentativa in range(tentativas):
        try:
            async with _get_gate().adquirir(background=background):
                return await processos_em_voo.em_thread_cancelavel(
                    _run_sync,
                    prompt,
                    model=model,
                    max_turns=max_turns,
                    timeout=timeout,
                    skill_mode=skill_mode,
                    thinking_tokens=thinking_tokens,
                )
        except ClaudeCliError as exc:
            ultimo_erro = exc
            if not exc.transient or tentativa == tentativas - 1:
                raise
            espera = _backoff(tentativa)
            logger.warning(
                "[ClaudeCLI] erro transitório (tentativa %d/%d): %s — retry em %.0fs",
                tentativa + 1,
                tentativas,
                exc,
                espera,
            )
            await asyncio.sleep(espera)
    raise ultimo_erro  # pragma: no cover — loop sempre retorna ou levanta antes


def _try_parse_envelope(stdout: str) -> dict | None:
    """Parseia o 1º objeto JSON do stdout (`--output-format json`), ou None.

    Não levanta: o chamador decide o que fazer quando não há envelope, pois um
    stdout sem JSON pode ser falha real OU apenas ruído acompanhando um exit code
    != 0 vindo de hook de sessão. `raw_decode` ignora 'Extra data' após o objeto —
    o CLI às vezes emite linhas adicionais (ruído, stream) depois do envelope.
    """
    texto = stdout.lstrip()
    if not texto:
        return None
    try:
        obj, _ = json.JSONDecoder().raw_decode(texto)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        inicio = texto.find("{")
        if inicio != -1:
            try:
                obj, _ = json.JSONDecoder().raw_decode(texto[inicio:])
                if isinstance(obj, dict):
                    return obj
            except json.JSONDecodeError:
                pass
    return None


async def generate_text(
    prompt: str,
    *,
    model: str,
    skill: str | None = None,
    expertise: str | None = None,
    timeout: float | None = None,
    thinking_tokens: int | None = None,
    contexto: LlmCallContext | None = None,
    conferir: Conferencia | None = None,
) -> str:
    """Gera texto livre. Retorna o conteúdo bruto do modelo (campo `result`).

    expertise: corpo editorial JÁ RESOLVIDO pelo caller (E-021: vem do banco por
    canal, via `editorial_skills.resolver_skill(...).corpo`). Quando informado, é
    INJETADO no prompt e roda fora do skill_mode (não ativa skill nativa nem herda
    o CLAUDE.md). É a fonte da verdade da expertise — o loader por arquivo saiu
    daqui (D-144 → E-021: banco).

    skill: nome de uma skill em `.claude/skills/`. Usado só como FALLBACK quando
    não há `expertise` — a skill é ATIVADA nativamente (`/<skill>`, rodando na raiz
    do projeto). Hoje os callers editoriais sempre passam `expertise`.

    thinking_tokens: liga o extended thinking (MAX_THINKING_TOKENS) só nesta
    chamada. Default None = herda o global (`claude_cli_max_thinking_tokens`).

    contexto: metadados editoriais (etapa/projeto/corte) só para a TELEMETRIA
    (D-353). Não altera a geração; a gravação é não-fatal.

    conferir: levanta quando o texto não serve ao caller; a chamada conta como falha.
    """
    if expertise:
        # Expertise resolvida pelo caller (banco) → injeta no prompt, sem skill_mode.
        entrada = f"{expertise}\n\n{prompt}"
        skill_mode = False
    else:
        entrada = f"/{skill}\n\n{prompt}" if skill else prompt
        skill_mode = skill is not None
    limite = _timeout_para_prompt(
        entrada, timeout if timeout is not None else settings.claude_cli_timeout
    )

    async def _executar() -> Resposta:
        envelope = await _run(
            entrada,
            model=model,
            max_turns=_UM_TURNO,
            timeout=limite,
            skill_mode=skill_mode,
            thinking_tokens=thinking_tokens,
            background=bool(contexto and contexto.background),
        )
        return Resposta(str(envelope.get("result", "")).strip(), envelope)

    return await conduzir(
        _executar,
        prompt=entrada,
        model=model,
        skill=skill,
        contexto=contexto,
        registrar=_registrar_telemetria,
        conferir=conferir,
    )


async def generate_json(
    prompt: str,
    *,
    model: str,
    skill: str | None = None,
    expertise: str | None = None,
    timeout: float | None = None,
    thinking_tokens: int | None = None,
    contexto: LlmCallContext | None = None,
) -> dict:
    """Gera JSON. Instrua o formato no prompt; extrai mesmo com markdown fences.

    Exemplo:
        >>> data = await generate_json("Gere {\"ok\": true} em JSON", model="haiku")
    """
    texto = await generate_text(
        prompt,
        model=model,
        skill=skill,
        expertise=expertise,
        timeout=timeout,
        thinking_tokens=thinking_tokens,
        contexto=contexto,
        conferir=_json_da_resposta,
    )
    return _json_da_resposta(texto)


def _json_da_resposta(texto: str) -> dict:
    """O JSON da resposta; o que a IA disse no lugar dele vai na mensagem do erro."""
    try:
        return _extract_json(texto)
    except json.JSONDecodeError as exc:
        raise RespostaSemJson(texto) from exc
