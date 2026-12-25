"""Toda falha de IA deixa a causa no `llm_calls` (#578).

O processo é real (um script Python no lugar do CLI) e o banco também, numa pasta
temporária: o que se prova é o que fica gravado, da saída do CLI até a rota que a tela lê.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
import subprocess
import sys

import pytest
from app.config import settings
from app.core import channel_paths
from app.domain.compartilhado.erros import ConfiguracaoAusente, ServicoExternoFalhou
from app.infrastructure import anthropic_api_client as api
from app.infrastructure import antigravity_cli_client as agy
from app.infrastructure import causa_da_falha, llm_calls_store, prazos_da_ia
from app.infrastructure import claude_cli_client as cli
from app.routers import claude_ia as rota

_LE_O_PROMPT = "import json, sys, time\nsys.stdin.readline()\n"
_TIMEOUT_CURTO_S = 5.0


@pytest.fixture(autouse=True)
def telemetria(tmp_path, monkeypatch):
    monkeypatch.setattr(channel_paths, "instance_root", lambda: tmp_path)
    monkeypatch.setattr(settings, "claude_cli_enabled", True)
    monkeypatch.setattr(settings, "claude_cli_retries", 0)
    monkeypatch.setattr(settings, "agy_cli_retries", 0)
    monkeypatch.setattr(agy, "_FOLGA_PROCESSO_SEG", 0.0)
    return tmp_path / "llm_calls.db"


def _cli_que_faz(monkeypatch, modulo, script: str) -> None:
    argv = [sys.executable, "-c", _LE_O_PROMPT + script]
    monkeypatch.setattr(modulo, "_montar_argv", lambda *_a: argv)


def _a_falha_gravada() -> dict:
    """A última chamada, como a tela a recebe."""
    chamadas = asyncio.run(rota.listar_llm_calls()).chamadas
    assert len(chamadas) == 1
    assert chamadas[0].sucesso is False
    return chamadas[0].model_dump()


def _envelope_de_erro(texto: str) -> str:
    return f"print(json.dumps({{'is_error': True, 'subtype': 'success', 'result': {texto!r}}}))\n"


@pytest.mark.parametrize("modulo", [cli, agy])
def test_timeout_grava_a_causa_e_o_que_o_cli_disse_antes(monkeypatch, modulo):
    _cli_que_faz(
        monkeypatch,
        modulo,
        "print('conectando ao servidor', file=sys.stderr, flush=True)\ntime.sleep(30)\n",
    )
    monkeypatch.setattr(prazos_da_ia, "_SEG_POR_MIL_CHARS", 0)

    with pytest.raises(causa_da_falha.ErroDoCli):
        asyncio.run(modulo.generate_text("p\n", model="m", timeout=_TIMEOUT_CURTO_S))

    falha = _a_falha_gravada()
    assert falha["erro_causa"] == "timeout"
    assert f"timeout de {_TIMEOUT_CURTO_S}s" in falha["erro_mensagem"]
    assert falha["erro_stderr"] == "conectando ao servidor"
    assert falha["erro_codigo_saida"] is None


@pytest.mark.parametrize("modulo", [cli, agy])
def test_codigo_de_saida_e_fim_do_stderr_ficam_gravados(monkeypatch, modulo):
    _cli_que_faz(
        monkeypatch,
        modulo,
        "print('x' * 5000, file=sys.stderr)\nprint('motivo no fim', file=sys.stderr)\nsys.exit(7)\n",
    )

    with pytest.raises(causa_da_falha.ErroDoCli):
        asyncio.run(modulo.generate_text("p\n", model="m"))

    falha = _a_falha_gravada()
    assert (falha["erro_causa"], falha["erro_codigo_saida"]) == ("codigo_de_saida", 7)
    assert falha["erro_stderr"].endswith("motivo no fim")
    assert len(falha["erro_stderr"]) <= 2000
    assert "código 7" in falha["erro_mensagem"]


@pytest.mark.parametrize(
    ("dito", "causa"),
    [
        ("API Error: 529 Overloaded.", "erro_do_modelo"),
        ("You've hit your session limit", "limite_da_assinatura"),
    ],
)
def test_erro_do_claude_diz_se_foi_o_limite_da_assinatura(monkeypatch, dito, causa):
    _cli_que_faz(monkeypatch, cli, _envelope_de_erro(dito) + "sys.exit(1)\n")

    with pytest.raises(cli.ClaudeCliError):
        asyncio.run(cli.generate_text("p\n", model="m"))

    falha = _a_falha_gravada()
    assert (falha["erro_causa"], falha["erro_codigo_saida"]) == (causa, 1)
    assert dito in falha["erro_mensagem"]


@pytest.mark.parametrize(
    ("script", "causa"),
    [
        ("print('Error: authentication required', file=sys.stderr)\nsys.exit(1)\n", "sem_login"),
        (
            "print(json.dumps({'event': 'result', 'result': "
            "{'status': 'ERROR', 'error': 'quota exceeded'}}))\n",
            "erro_do_modelo",
        ),
    ],
)
def test_erro_do_gemini_separa_a_falta_de_login(monkeypatch, script, causa):
    _cli_que_faz(monkeypatch, agy, script)

    with pytest.raises(agy.AntigravityCliError):
        asyncio.run(agy.generate_text("p\n", model="m"))

    assert _a_falha_gravada()["erro_causa"] == causa


@pytest.mark.parametrize("dito", ["Prefiro conversar antes.", "[1, 2]"])
def test_resposta_que_nao_e_o_json_pedido_e_falha_e_guarda_a_resposta(monkeypatch, dito):
    _cli_que_faz(monkeypatch, cli, f"print(json.dumps({{'result': {dito!r}}}))\n")

    with pytest.raises(ValueError):
        asyncio.run(cli.generate_json("p\n", model="m"))

    falha = _a_falha_gravada()
    assert falha["erro_causa"] == "resposta_invalida"
    assert falha["resposta"] == dito


def test_resposta_que_nao_e_json_do_gemini_tambem_e_falha(monkeypatch):
    _cli_que_faz(
        monkeypatch,
        agy,
        "print(json.dumps({'event': 'result', 'result': "
        "{'status': 'SUCCESS', 'response': 'só conversa'}}))\n",
    )

    with pytest.raises(ValueError):
        asyncio.run(agy.generate_json("p\n", model="m"))

    assert _a_falha_gravada()["erro_causa"] == "resposta_invalida"


@pytest.mark.parametrize("modulo", [cli, agy])
def test_cli_que_nao_abre_diz_qual_programa_faltou(monkeypatch, modulo):
    """O erro do Windows não traz o caminho: "The system cannot find the file specified"."""

    def sem_o_arquivo(*_a, **_k):
        raise FileNotFoundError(2, "The system cannot find the file specified")

    monkeypatch.setattr(modulo, "_montar_argv", lambda *_a: ["/nao/existe/cli"])
    monkeypatch.setattr(subprocess, "Popen", sem_o_arquivo)

    with pytest.raises(causa_da_falha.ErroDoCli):
        asyncio.run(modulo.generate_text("p", model="m"))

    falha = _a_falha_gravada()
    assert falha["erro_causa"] == "configuracao"
    assert "/nao/existe/cli" in falha["erro_mensagem"]


def test_excecao_inesperada_tambem_deixa_a_causa(monkeypatch):
    """Antes só o `ClaudeCliError` era gravado: a exceção inesperada sumia."""

    def quebra(*_a, **_k):
        raise RuntimeError("quebrou por dentro")

    monkeypatch.setattr(cli, "_run_sync", quebra)

    with pytest.raises(RuntimeError):
        asyncio.run(cli.generate_text("p", model="m"))

    falha = _a_falha_gravada()
    assert (falha["erro_causa"], falha["erro_mensagem"]) == ("inesperada", "quebrou por dentro")


def test_cancelar_nao_e_falha(monkeypatch):
    _cli_que_faz(monkeypatch, cli, "time.sleep(30)\n")

    async def _cancelar_no_meio():
        tarefa = asyncio.create_task(cli.generate_text("p\n", model="m"))
        await asyncio.sleep(0.2)
        tarefa.cancel()
        with pytest.raises(asyncio.CancelledError):
            await tarefa

    asyncio.run(_cancelar_no_meio())

    assert asyncio.run(rota.listar_llm_calls()).chamadas == []


@pytest.mark.parametrize(
    ("origem", "erro", "causa"),
    [
        (TimeoutError(), ServicoExternoFalhou("A API não respondeu em 5s."), "timeout"),
        (None, ServicoExternoFalhou("A API respondeu 529"), "erro_do_servico"),
        (None, ConfiguracaoAusente("falta a chave"), "configuracao"),
    ],
)
def test_falha_pela_api_tambem_tem_causa(monkeypatch, origem, erro, causa):
    async def _falhar(*_a):
        raise erro from origem

    monkeypatch.setattr(api, "_chamar", _falhar)

    with pytest.raises(type(erro)):
        asyncio.run(api.generate_text("p", model="sonnet"))

    falha = _a_falha_gravada()
    assert (falha["erro_causa"], falha["erro_mensagem"]) == (causa, str(erro))


# ─── Segredo não vai para o banco ───────────────────────────────────────────

_SEGREDO = "Xk29fjQ0aLmPz81TtRw"


@pytest.mark.parametrize(
    "linha",
    [
        f"Authorization: Bearer {_SEGREDO}",
        f'{{"Authorization": "Basic {_SEGREDO}"}}',
        f"Cookie: a=1; sessao={_SEGREDO}",
        f"using bearer {_SEGREDO}",
        f"ANTHROPIC_API_KEY={_SEGREDO}",
        f'{{"client_secret": "{_SEGREDO}", "x": 1}}',
        f"refresh_token: '{_SEGREDO}'",
        f"--password={_SEGREDO} --verbose",
        f"open https://accounts.google.com/o/oauth2/auth?state=1&code={_SEGREDO}",
        f"proxy http://operador:{_SEGREDO}@10.0.0.1:8080",
        f"key sk-ant-api03-{_SEGREDO}",
        f"key ya29.{_SEGREDO}",
        f"key AIza{_SEGREDO}{_SEGREDO}",
        f"key ghp_{_SEGREDO}",
        f"key eyJhbGciOiJI.{_SEGREDO}.{_SEGREDO}",
        f"-----BEGIN PRIVATE KEY-----\n{_SEGREDO}\n-----END PRIVATE KEY-----",
        f'{{"corpo": "{{\\"access_token\\": \\"{_SEGREDO}\\"}}"}}',
        f"agy --token {_SEGREDO} --model x",
        f"x-api-key {_SEGREDO}",
        f"sessionKey={_SEGREDO}",
    ],
)
def test_segredo_no_stderr_nao_chega_ao_banco(monkeypatch, linha, telemetria):
    _cli_que_faz(
        monkeypatch, cli, f"print({linha!r}, 'e o motivo', file=sys.stderr)\nsys.exit(1)\n"
    )

    with pytest.raises(cli.ClaudeCliError) as erro:
        asyncio.run(cli.generate_text("p\n", model="m"))

    falha = _a_falha_gravada()
    assert _SEGREDO not in json.dumps(falha)
    assert _SEGREDO not in str(erro.value)
    assert "[oculto]" in falha["erro_stderr"]


def test_segredo_da_configuracao_some_pelo_valor(monkeypatch):
    """Sem nome nem formato que o denuncie: o app conhece o valor."""
    monkeypatch.setattr(settings, "ia_anthropic_api_key", "valor-sem-formato")
    monkeypatch.setenv("MINHA_SENHA", "outra-coisa-secreta")

    limpo = causa_da_falha.sem_segredos("recebi valor-sem-formato e outra-coisa-secreta aqui")

    assert limpo == "recebi [oculto] e [oculto] aqui"


def test_segredo_partido_pelo_corte_nao_sobra(monkeypatch):
    """O corte do stderr cai no meio do token: quem corta antes de limpar deixa a metade."""
    fim = "y" * 1990
    monkeypatch.setattr(settings, "ia_anthropic_api_key", "")

    gravado = causa_da_falha.fim_do_stderr(f"sk-ant-{_SEGREDO} {fim}")

    assert gravado is not None
    assert _SEGREDO[-8:] not in gravado


@pytest.mark.parametrize(
    "texto",
    [
        "API Error: 529 Overloaded. max_tokens=32000, código 1 em C:\\DEV\\x.py:10",
        "OAuth token expired: rode `claude` e entre de novo",
        "invalid API key provided; the password authentication-flow failed 401",
    ],
)
def test_texto_comum_passa_inteiro(texto):
    assert causa_da_falha.sem_segredos(texto) == texto


def test_stderr_enorme_nao_trava():
    async def _limpar():
        async with asyncio.timeout(5):
            return await asyncio.to_thread(causa_da_falha.fim_do_stderr, "token-a" * 100_000)

    assert asyncio.run(_limpar())


# ─── O banco que já existe ──────────────────────────────────────────────────


def test_banco_antigo_ganha_as_colunas_sem_perder_linha(telemetria):
    with sqlite3.connect(telemetria) as conn:
        conn.execute(
            "CREATE TABLE llm_calls (id TEXT PRIMARY KEY, ts TEXT NOT NULL, etapa TEXT, model TEXT,"
            " projeto_id TEXT, corte_id TEXT, prompt TEXT, resposta TEXT, tokens_in INTEGER,"
            " tokens_out INTEGER, custo_usd REAL, duracao_ms_servidor REAL, latencia_ms_wall REAL,"
            " sucesso INTEGER NOT NULL DEFAULT 1, erro_tipo TEXT)"
        )
        conn.execute(
            "INSERT INTO llm_calls (id, ts, sucesso, erro_tipo) VALUES ('velha', '2026', 0, 'X')"
        )

    llm_calls_store.gravar_llm_call(
        llm_calls_store.LlmCallRecord(sucesso=False, erro_causa="timeout", erro_codigo_saida=1)
    )

    nova, velha = llm_calls_store.listar_llm_calls()
    assert (nova["erro_causa"], nova["erro_codigo_saida"]) == ("timeout", 1)
    assert (velha["id"], velha["erro_tipo"], velha["erro_causa"]) == ("velha", "X", None)
