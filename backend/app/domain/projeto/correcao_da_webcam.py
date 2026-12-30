"""O que o bruto corrige na webcam, em cada pedaço de um trecho da live (RN-56).

O atraso muda no instante em que a câmera engasga, e não na emenda do corte: o trecho que
atravessa a virada se divide nela.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.compartilhado.atraso_da_webcam import SOBRA_MINIMA_MS, obter_atraso_firme
from app.domain.projeto.sincronia_da_live import Degrau, obter_atraso_no_instante


@dataclass(frozen=True)
class PedacoDaCorrecao:
    """De quando a quando, no tempo da live, a webcam anda `atraso_ms` (0 = fica como está)."""

    inicio_seg: float
    fim_seg: float
    atraso_ms: int


def dividir_na_virada(
    trecho: tuple[float, float], degraus: list[Degrau], live_inteira_ms: int
) -> tuple[PedacoDaCorrecao, ...]:
    """O trecho inteiro, em ordem, dividido onde a correção muda de valor.

    Exemplo: live 700 ms atrasada, com mais 300 ms a partir dos 110 s:
        >>> [
        ...     (p.inicio_seg, p.fim_seg, p.atraso_ms)
        ...     for p in dividir_na_virada((100.0, 130.0), [Degrau(110.0, 900.0, 300)], 700)
        ... ]
        [(100.0, 110.0, 700), (110.0, 130.0, 1000)]
    """
    inicio, fim = trecho
    viradas = {b for d in degraus for b in (d.inicio_seg, d.fim_seg) if inicio < b < fim}
    pontos = [inicio, *sorted(viradas), fim]
    pedacos: list[PedacoDaCorrecao] = []
    for de, ate in zip(pontos, pontos[1:], strict=False):
        atraso_ms = _corrigir_em(de, ate, degraus, live_inteira_ms)
        if pedacos and pedacos[-1].atraso_ms == atraso_ms:
            de = pedacos.pop().inicio_seg
        pedacos.append(PedacoDaCorrecao(de, ate, atraso_ms))
    return tuple(pedacos)


def _corrigir_em(de: float, ate: float, degraus: list[Degrau], live_inteira_ms: int) -> int:
    total = obter_atraso_firme(live_inteira_ms) + obter_atraso_no_instante(degraus, (de + ate) / 2)
    # Webcam adiantada no zero da live: não há imagem de antes, e o pedaço sai como está.
    # Decidido aqui para o registro do bruto e a tela não o contarem como corrigido.
    sem_imagem = de + total / 1000 < 0
    return 0 if sem_imagem or abs(total) < SOBRA_MINIMA_MS else total
