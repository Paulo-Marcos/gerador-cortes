"""Quantos trechos do bruto o ffmpeg corta ao mesmo tempo.

Um corte de trecho sozinho não ocupa a máquina: boa parte do tempo é abrir a fonte e
buscar o ponto. Alguns ao mesmo tempo aproveitam essa sobra. O job do bruto segue
exclusivo no worker, então as trilhas nunca rodam ao lado de um render (ADR-0014).
"""

import logging
import os
from typing import Any

from app.infrastructure.memoria import folga_minima_de_ram_mb, ram_disponivel_mb
from app.infrastructure.render import bruto_pipeline

logger = logging.getLogger(__name__)

# Medido em 4 núcleos, 1080p: 3 trilhas cortam de 13% a 30% do tempo e somam ~0,9 GB de
# pico; 2 cortam de 12% a 26%, com ~0,6 GB.
_TRILHAS_PADRAO = 3


def _trilhas_configuradas() -> int:
    valor = os.getenv("BRUTO_TRECHOS_EM_PARALELO", "").strip()
    return max(1, int(valor)) if valor.isdecimal() else _TRILHAS_PADRAO


def trilhas_do_bruto(qtd_trechos: int) -> int:
    """Quantas trilhas usar agora: só passa de uma com a folga de RAM do portão (D-441)."""
    trilhas = min(_trilhas_configuradas(), max(1, qtd_trechos))
    if trilhas == 1:
        return 1
    livre, folga = ram_disponivel_mb(), folga_minima_de_ram_mb()
    if livre is not None and livre < folga:
        logger.info("[Bruto] trechos em série: RAM livre %.0fMB < %.0fMB", livre, folga)
        return 1
    logger.info("[Bruto] %d trechos em %d trilhas", qtd_trechos, trilhas)
    return trilhas


def build_bruto_pipeline(
    *, segmentos: list[tuple[float, float]], **campos: Any
) -> bruto_pipeline.BrutoPipeline:
    """O pipeline do bruto, com as trilhas que a máquina comporta agora.

    Quem pede o bruto pede o vídeo, não o paralelismo: a chamada é a mesma com ou sem ele.
    """
    return bruto_pipeline.build_bruto_pipeline(
        segmentos=segmentos, trilhas=trilhas_do_bruto(len(segmentos)), **campos
    )
