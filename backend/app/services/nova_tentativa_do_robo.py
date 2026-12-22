"""Uma segunda chance quando o navegador do robô não abre (RN-55, #580).

O Chrome que não abre costuma abrir logo em seguida, e o operador só repetia o clique.
A repetição é uma só e vale apenas antes de existir aba: depois do upload, repetir
publicaria o vídeo duas vezes.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Awaitable, Callable

from app.services.causa_do_erro_do_robo import mensagem_do_erro, nao_abriu_o_navegador

logger = logging.getLogger(__name__)

AoAbrirNaSegunda = Callable[[Exception], Awaitable[None]]


async def subir_com_nova_tentativa(
    subir: Callable[[], Awaitable[dict]],
    *,
    ao_abrir_na_segunda: AoAbrirNaSegunda | None = None,
    parar: threading.Event | None = None,
) -> dict:
    """Sobe o vídeo e, se o navegador não abrir, tenta mais uma vez.

    `ao_abrir_na_segunda` recebe a primeira falha quando a segunda tentativa conseguiu
    abrir, mesmo que o envio pare depois por outro motivo. `parar` é o cancelamento do
    lote: quem cancelou não quer ver o robô abrindo outra janela.
    """
    try:
        return await subir()
    except Exception as exc:
        if not nao_abriu_o_navegador(exc) or (parar is not None and parar.is_set()):
            raise
        primeira = exc

    logger.info("[Robô] o navegador não abriu; tentando de novo: %s", mensagem_do_erro(primeira))
    try:
        relatorio = await subir()
    except Exception as exc:
        if not nao_abriu_o_navegador(exc):
            await _avisar(ao_abrir_na_segunda, primeira)
        raise
    await _avisar(ao_abrir_na_segunda, primeira)
    return relatorio


async def _avisar(ao_abrir_na_segunda: AoAbrirNaSegunda | None, primeira: Exception) -> None:
    if ao_abrir_na_segunda is not None:
        await ao_abrir_na_segunda(primeira)
