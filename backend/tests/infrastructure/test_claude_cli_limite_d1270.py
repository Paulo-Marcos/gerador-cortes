"""O limite da assinatura é reconhecido no cliente do CLI e não se repete (D-1270)."""

from __future__ import annotations

import json

import pytest
from app.infrastructure import claude_cli_client, processos_em_voo


class _ProcessoDoCli:
    """O `claude -p` que devolve um envelope de erro, como o medido em 02/12/2026."""

    returncode = 1

    def __init__(self, resultado: str):
        self._stdout = json.dumps(
            {"type": "result", "subtype": "success", "is_error": True, "result": resultado}
        ).encode()

    def communicate(self, input=None, timeout=None):
        return self._stdout, b""


@pytest.fixture
def cli_que_responde(monkeypatch):
    """Troca o processo do CLI e conta quantas vezes ele foi aberto."""
    aberturas: list[list[str]] = []

    def _preparar(resultado: str) -> list[list[str]]:
        def _abrir(self, argv, **_kwargs):
            aberturas.append(argv)
            return _ProcessoDoCli(resultado)

        # O argv real procura o binário `claude`, que o CI (Linux) não tem.
        monkeypatch.setattr(claude_cli_client, "_montar_argv", lambda *_args: ["claude"])
        monkeypatch.setattr(processos_em_voo.ProcessoCancelavel, "abrir", _abrir)
        monkeypatch.setattr(claude_cli_client, "_backoff", lambda _tentativa: 0.0)
        monkeypatch.setattr(claude_cli_client, "_registrar_telemetria", lambda **_kw: None)
        monkeypatch.setattr(claude_cli_client.settings, "claude_cli_enabled", True)
        monkeypatch.setattr(claude_cli_client.settings, "claude_cli_retries", 2)
        return aberturas

    return _preparar


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "aviso",
    [
        "You've hit your 5-hour limit · resets 3:10pm (America/Sao_Paulo)",
        "You've hit your session limit · resets 2:20pm (America/Sao_Paulo)",
        "You've hit your weekly limit",
        "Claude AI usage limit reached|1764702600",
    ],
)
async def test_limite_da_assinatura_tem_tipo_proprio_e_nao_se_repete(cli_que_responde, aviso):
    aberturas = cli_que_responde(aviso)

    with pytest.raises(claude_cli_client.LimiteDoClaude) as erro:
        await claude_cli_client.generate_text("oi", model="haiku")

    assert aviso in str(erro.value)
    assert len(aberturas) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "aviso",
    ["API Error: 529 Overloaded", "API Error: 429 This request would exceed your rate limit"],
)
async def test_sobrecarga_continua_transitoria(cli_que_responde, aviso):
    aberturas = cli_que_responde(aviso)

    with pytest.raises(claude_cli_client.ClaudeCliError) as erro:
        await claude_cli_client.generate_text("oi", model="haiku")

    assert not isinstance(erro.value, claude_cli_client.LimiteDoClaude)
    assert len(aberturas) == 3
