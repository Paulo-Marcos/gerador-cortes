"""O ajuste de sincronia que o operador faz num SHORT (RN-88).

A live veio com a boca fora da voz, e o bruto a herdou. Refazer o bruto por causa de um
short é caro; aqui se corrige só o que o short mostra, por cima do que o bruto já traz.

Mesma convenção da parte do corte (RN-64): anda a IMAGEM, e a voz e a legenda ficam.
``atraso_ms > 0`` = a boca aparece depois da voz, e o short mostra em ``t`` o quadro de
``t + atraso`` do bruto.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, get_args

from app.domain.compartilhado.erros import PedidoInvalido

AlvoDoShort = Literal["webcam", "imagem"]

# Perto de uma emenda do bruto, `t + atraso` já é o trecho seguinte: a imagem corta antes da
# voz, pelo tamanho do atraso. É também o alcance da medida automática. Além disto,
# corrige-se no corte (RN-64), que lê a live.
ATRASO_MAXIMO_MS = 1500


@dataclass(frozen=True)
class SincroniaDoShort:
    """``atraso_ms`` ausente = automático (`sincronia_automatica`); zero = "como está"; outro
    valor = ajustado à mão."""

    atraso_ms: int | None = None
    alvo: AlvoDoShort = "webcam"


def validar(atraso_ms: int | None, alvo: str) -> SincroniaDoShort:
    """O ajuste do pedido; `PedidoInvalido` diz ao operador o que não cabe."""
    if alvo not in get_args(AlvoDoShort):
        raise PedidoInvalido("Escolha se o ajuste é da webcam ou da imagem toda.")
    if atraso_ms is not None and abs(atraso_ms) > ATRASO_MAXIMO_MS:
        raise PedidoInvalido(
            "No short o ajuste vai até 1,5 segundo para cada lado. Acima disso, ajuste a "
            "sincronia no corte e refaça o bruto."
        )
    return SincroniaDoShort(atraso_ms, "webcam" if alvo == "webcam" else "imagem")
