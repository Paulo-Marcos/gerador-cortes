"""Wrapper thin sobre google-genai — client singleton e geração de imagens."""

import asyncio
import logging
import os
from collections.abc import Awaitable
from dataclasses import dataclass
from typing import Any

from app.config import settings
from app.infrastructure import fila_ia
from google import genai

logger = logging.getLogger(__name__)

# Cache do client para reutilização (thread-safe pelo GIL)
_client: genai.Client | None = None


def _get_client() -> genai.Client:
    """Retorna client singleton, instanciado lazy."""
    global _client
    if _client is None:
        api_key = os.environ.get("GEMINI_API_KEY", settings.gemini_api_key)
        _client = genai.Client(api_key=api_key)
    return _client


# ── Fila global (D-417) ─────────────────────────────────────────────────────
# `contexto` serve só à fila — não altera a geração. O anúncio em si vive em
# `fila_ia`, compartilhado com o Claude.


@dataclass(frozen=True)
class GeminiCallContext:
    """Etapa e alvo da chamada, para a fila global. Todos opcionais."""

    etapa: str | None = None
    projeto_id: str | None = None
    corte_id: str | None = None


async def generate_image(
    prompt: str,
    *,
    model: str,
    contexto: GeminiCallContext | None = None,
) -> bytes:
    """Gera uma imagem via Gemini e retorna os bytes.

    Exemplo:
        >>> img_bytes = await generate_image("Um gato laranja", model="gemini-2.5-flash-image")
    """

    def _call_sync() -> bytes:
        client = _get_client()
        response = client.models.generate_content(
            model=model,
            contents=[prompt],
        )
        for part in response.parts:
            if part.inline_data is not None:
                return part.as_image().image_bytes
        raise ValueError("Gemini retornou sucesso mas sem imagem no response.parts")

    return await _com_anuncio(asyncio.to_thread(_call_sync), contexto)


def listar_modelos() -> list[tuple[str, str]]:
    """Os modelos que a chave do Gemini alcança e que geram conteúdo, como (id, nome).

    Lista vazia sem chave ou quando a API não responde: a tela mostra o que está
    escolhido e segue funcionando.
    """
    if not os.environ.get("GEMINI_API_KEY", settings.gemini_api_key):
        return []
    try:
        modelos = [
            (m.name.removeprefix("models/"), m.display_name or m.name)
            for m in _get_client().models.list()
            if m.name and "generateContent" in (m.supported_actions or [])
        ]
    except Exception as exc:  # noqa: BLE001 — rede, chave revogada, cota: a tela não cai
        logger.warning("[GeminiClient] não foi possível listar os modelos: %s", exc)
        return []
    return sorted(modelos)


async def _com_anuncio(chamada: Awaitable[Any], contexto: GeminiCallContext | None) -> Any:
    """Roda a chamada anunciando início e desfecho na fila global."""
    chave = fila_ia.anunciar_inicio(
        contexto.etapa if contexto else None,
        projeto_id=contexto.projeto_id if contexto else None,
        corte_id=contexto.corte_id if contexto else None,
    )
    try:
        resultado = await chamada
    except BaseException as exc:
        fila_ia.anunciar_fim(chave, sucesso=False, erro=fila_ia.mensagem_de(exc))
        raise
    fila_ia.anunciar_fim(chave, sucesso=True)
    return resultado
