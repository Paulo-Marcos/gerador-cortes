"""Os erros do Claude CLI e o reconhecimento do limite da assinatura (D-1270)."""

from __future__ import annotations

import re

# O CLI devolve o limite como um envelope de erro comum (`subtype=success`), então
# só o texto o distingue. Medido em 02/12/2026: "You've hit your 5-hour limit ·
# resets 3:10pm" e "You've hit your session limit". Não casa com o "rate limit" do
# 429, que é sobrecarga e cede esperando.
_AVISO_DE_LIMITE = re.compile(r"\bhit your .{0,40}\blimit\b|\busage limit reached\b", re.IGNORECASE)


class ClaudeCliError(RuntimeError):
    """Falha ao invocar o Claude CLI.

    `transient=True` marca falhas que valem retry (overload, limite de
    concorrência, error_during_execution) — vs. erros de config (não-retryable).
    """

    def __init__(self, message: str, *, transient: bool = False):
        super().__init__(message)
        self.transient = transient


class LimiteDoClaude(ClaudeCliError):
    """O limite de uso da assinatura acabou: repetir agora não adianta.

    Quem roda em lote para aqui; as próximas chamadas falhariam do mesmo jeito.
    """


def erro_do_envelope(envelope: dict) -> ClaudeCliError:
    """O erro que o envelope `is_error` conta."""
    resultado = str(envelope.get("result"))[:300]
    mensagem = f"Claude CLI erro (subtype={envelope.get('subtype', '?')}): {resultado}"
    if _AVISO_DE_LIMITE.search(resultado):
        return LimiteDoClaude(mensagem)
    # is_error costuma ser transitório (overload/concorrência/error_during_execution).
    return ClaudeCliError(mensagem, transient=True)
