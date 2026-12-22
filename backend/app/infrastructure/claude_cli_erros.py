"""Os erros do Claude CLI e o reconhecimento do limite da assinatura (D-1270)."""

from __future__ import annotations

import re

from app.infrastructure import causa_da_falha, disjuntor_ia

# O CLI devolve o limite como um envelope de erro comum (`subtype=success`), então
# só o texto o distingue. Medido em 02/12/2026: "You've hit your 5-hour limit ·
# resets 3:10pm" e "You've hit your session limit". "reached your … limit" e "out of
# usage credits/extra usage" vêm dos textos do CLI 2.1.330. Não casa com o "rate
# limit" do 429, que é sobrecarga e cede esperando.
_AVISO_DE_LIMITE = re.compile(
    r"\b(hit|reached) your .{0,40}\blimit\b"
    r"|\busage limit reached\b"
    r"|\bout of (usage credits|extra usage)\b",
    re.IGNORECASE,
)


class ClaudeCliError(causa_da_falha.ErroDoCli):
    """Falha ao invocar o Claude CLI.

    `transient=True` marca falhas que valem retry (overload, limite de
    concorrência, error_during_execution) — vs. erros de config (não-retryable).
    """


class LimiteDoClaude(ClaudeCliError):
    """O limite de uso da assinatura acabou: repetir agora não adianta.

    Quem roda em lote para aqui; as próximas chamadas falhariam do mesmo jeito.
    """


class ClaudeSuspenso(disjuntor_ia.IaSuspensa, LimiteDoClaude):
    """O disjuntor do Claude está aberto (RN-52).

    É também um `LimiteDoClaude` porque pede o mesmo de quem roda em lote: parar e
    deixar o resto pendente, em vez de tomar a recusa por item sem resposta.
    """


def erro_do_envelope(
    envelope: dict, *, codigo_saida: int | None = None, stderr: str | None = None
) -> ClaudeCliError:
    """O erro que o envelope `is_error` conta."""
    # Sem segredo antes do corte: token partido ao meio não seria reconhecido.
    resultado = causa_da_falha.sem_segredos(str(envelope.get("result")))[:300]
    mensagem = f"Claude CLI erro (subtype={envelope.get('subtype', '?')}): {resultado}"
    if _AVISO_DE_LIMITE.search(resultado):
        return LimiteDoClaude(
            mensagem,
            causa=causa_da_falha.LIMITE_DA_ASSINATURA,
            codigo_saida=codigo_saida,
            stderr=stderr,
        )
    # is_error costuma ser transitório (overload/concorrência/error_during_execution).
    return ClaudeCliError(
        mensagem,
        transient=True,
        causa=causa_da_falha.ERRO_DO_MODELO,
        codigo_saida=codigo_saida,
        stderr=stderr,
    )
