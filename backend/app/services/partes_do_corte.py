"""As partes de sincronia ao dividir e juntar cortes (RN-64).

Fora do `corte.py`, que está no teto da catraca de tamanho (D-771).
"""

import json

from app.domain.corte.sincronia_por_parte import (
    DURACAO_MINIMA_SEG,
    ParteDaSincronia,
    gravar_partes,
    ler_partes,
    recortar_partes,
    validar_partes,
)
from app.models import Corte


def dividir_a_sincronia(corte: Corte, ponto_seg: float) -> str:
    """Deixa no corte as partes da esquerda do ponto e devolve as da direita, em JSON.
    A que cruza o ponto continua valendo dos dois lados."""
    partes = ler_partes(corte.sincronia_por_parte)
    corte.sincronia_por_parte = gravar_partes(_recortar(partes, 0.0, ponto_seg))
    return gravar_partes(_recortar(partes, ponto_seg, float("inf")))


def juntar_a_sincronia(primeiro: Corte, segundo: Corte) -> None:
    """O corte que sobrevive leva as partes dos dois, cada uma dentro do corte de onde veio."""
    juntas = [
        parte
        for corte in (primeiro, segundo)
        for parte in _recortar(
            ler_partes(corte.sincronia_por_parte),
            float(corte.inicio_seg or 0.0),
            float(corte.fim_seg or 0.0),
        )
    ]
    # Pelo mesmo crivo do pedido: a soma dos dois também tem de caber no bruto.
    primeiro.sincronia_por_parte = gravar_partes(validar_partes(json.loads(gravar_partes(juntas))))


def _recortar(
    partes: list[ParteDaSincronia], inicio_seg: float, fim_seg: float
) -> list[ParteDaSincronia]:
    """Sem a sobra curta demais: gravada, ela faria o próximo Salvar ser recusado."""
    recortadas = recortar_partes(partes, inicio_seg, fim_seg)
    return [p for p in recortadas if p.fim_seg - p.inicio_seg >= DURACAO_MINIMA_SEG]
