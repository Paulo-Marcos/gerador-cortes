"""O que toda chamada de IA tem em volta, seja qual for o provider (#578).

Anunciar na fila global, conferir a resposta, gravar a telemetria e encerrar o anúncio
eram repetidos em cada cliente, e cada cópia esquecia um caso: a exceção inesperada e a
resposta que não era JSON não deixavam registro de falha.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from app.infrastructure import causa_da_falha, fila_ia
from app.infrastructure.disjuntor_ia import Chamada, IaSuspensa

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class LlmCallContext:
    """Contexto editorial de uma chamada, para a telemetria (D-353).

    Todos opcionais — `None` é aceitável e gravado como tal. `etapa` costuma ser a
    skill_key (ex.: "cortador-expert"); `projeto_id`/`corte_id` amarram a chamada
    ao trabalho que a originou (quando o caller os conhece).
    """

    etapa: str | None = None
    projeto_id: str | None = None
    corte_id: str | None = None
    # Nas etapas de short, o corte não basta: dois trechos do mesmo corte
    # geram separado, e o selo de quem gerou precisa saber de qual.
    short_id: str | None = None
    # Trabalho de fundo (varredura de ranking, jobs em lote) cede a vez para o
    # interativo na fila do CLI. Ver `_GateClaudeCli`.
    background: bool = False


@dataclass(frozen=True)
class Resposta:
    """O texto do modelo e o envelope de onde a telemetria tira tokens e custo."""

    texto: str = ""
    envelope: dict | None = None


# Recebe o texto e levanta quando ele não serve ao chamador (ex.: não é JSON).
Conferencia = Callable[[str], object]


async def conduzir(
    executar: Callable[[], Awaitable[Resposta]],
    *,
    prompt: str,
    model: str,
    skill: str | None,
    contexto: LlmCallContext | None,
    registrar: Callable[..., None],
    conferir: Conferencia | None = None,
    chamada: Chamada | None = None,
) -> str:
    """Roda a chamada e devolve o texto, com a fila e a telemetria em dia.

    A resposta que não passa no `conferir` é falha da chamada, e não um sucesso com
    problema depois: assim ela entra no `llm_calls` com a causa. O cancelamento só
    encerra o anúncio, porque quem parou foi o operador.

    `chamada` é a identidade no disjuntor (RN-52); sem ela, ninguém conta as falhas. A
    chamada recusada por ele não vira registro: o CLI não foi chamado.
    """
    if chamada is not None:
        await chamada.passar()
    contexto = contexto or LlmCallContext()
    # Latência de parede: execução, novas tentativas e espera na fila (o que o operador
    # de fato esperou), complementando o `duration_ms` do envelope.
    inicio = time.perf_counter()
    chave = fila_ia.anunciar_inicio(
        contexto.etapa or skill, projeto_id=contexto.projeto_id, corte_id=contexto.corte_id
    )
    resposta = Resposta()

    def _gravar(erro: Exception | None) -> None:
        registrar(
            prompt=prompt,
            resposta=resposta.texto,
            model=model,
            skill=skill,
            contexto=contexto,
            envelope=resposta.envelope,
            latencia_ms=(time.perf_counter() - inicio) * 1000.0,
            erro=erro,
        )

    try:
        resposta = await executar()
        _conferir(resposta.texto, conferir, chamada)
    except BaseException as exc:
        if isinstance(exc, Exception) and not isinstance(exc, IaSuspensa):
            _gravar(exc)
        # Sem isto o job ficaria "rodando" na fila para sempre.
        fila_ia.anunciar_fim(chave, sucesso=False, erro=fila_ia.mensagem_de(exc))
        raise
    _gravar(None)
    fila_ia.anunciar_fim(chave, sucesso=True)
    return resposta.texto


def _conferir(texto: str, conferir: Conferencia | None, chamada: Chamada | None) -> None:
    """Confere a resposta e conta o desfecho: responder errado também é falhar."""
    try:
        if conferir is not None:
            conferir(texto)
    except Exception as exc:
        if chamada is not None:
            chamada.falhou(exc)
        raise
    if chamada is not None:
        chamada.acertou()


def _tokens_do_envelope(envelope: dict) -> tuple[int | None, int | None]:
    """Extrai (tokens_in, tokens_out) do `usage` do envelope — BEST-EFFORT.

    O CLI pode ou não emitir `usage`, e o formato varia (chaves estilo Anthropic
    `input_tokens`/`output_tokens` ou estilo OpenAI `prompt_tokens`/
    `completion_tokens`). Qualquer ausência/formato inesperado → `None` (a
    telemetria grava o que houver, sem falhar).
    """
    usage = envelope.get("usage")
    if not isinstance(usage, dict):
        return None, None

    def _int(*chaves: str) -> int | None:
        for chave in chaves:
            valor = usage.get(chave)
            if isinstance(valor, (int, float)):
                return int(valor)
        return None

    return _int("input_tokens", "prompt_tokens"), _int("output_tokens", "completion_tokens")


def registrar_telemetria(
    *,
    prompt: str,
    resposta: str,
    model: str,
    skill: str | None,
    contexto: LlmCallContext | None,
    envelope: dict | None,
    latencia_ms: float,
    erro: BaseException | None,
) -> None:
    """Grava a telemetria da chamada — NÃO-FATAL (D-353).

    Qualquer exceção aqui (banco travado, disco cheio, etc.) é engolida com um
    `logger.warning`: telemetria NUNCA pode quebrar uma geração de produção. A
    `etapa` cai na `skill` quando o contexto não a informou. `erro` é a exceção
    da chamada, ou None quando ela deu certo — o sucesso e a causa saem dele.
    """
    try:
        from app.infrastructure import llm_calls_store

        tokens_in, tokens_out = _tokens_do_envelope(envelope) if envelope else (None, None)
        falha = causa_da_falha.descrever(erro) if erro is not None else None
        llm_calls_store.gravar_llm_call(
            llm_calls_store.LlmCallRecord(
                etapa=(contexto.etapa if contexto else None) or skill,
                model=model,
                projeto_id=contexto.projeto_id if contexto else None,
                corte_id=contexto.corte_id if contexto else None,
                short_id=contexto.short_id if contexto else None,
                prompt=prompt,
                resposta=resposta,
                tokens_in=tokens_in,
                tokens_out=tokens_out,
                custo_usd=(envelope.get("total_cost_usd") if envelope else None),
                duracao_ms_servidor=(envelope.get("duration_ms") if envelope else None),
                latencia_ms_wall=latencia_ms,
                sucesso=erro is None,
                erro_tipo=type(erro).__name__ if erro is not None else None,
                erro_causa=falha.causa if falha else None,
                erro_mensagem=falha.mensagem if falha else None,
                erro_codigo_saida=falha.codigo_saida if falha else None,
                erro_stderr=falha.stderr if falha else None,
            )
        )
    except Exception as exc:  # noqa: BLE001 — telemetria é best-effort, nunca fatal
        logger.warning("[IA] falha ao gravar telemetria da chamada: %s", exc)
