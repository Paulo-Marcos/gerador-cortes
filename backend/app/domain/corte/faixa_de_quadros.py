"""O plano da filmstrip do editor: quantos quadros, de quanto em quanto tempo (D-1159).

A linha do tempo do editor tem régua, filmstrip e onda (DIRECAO §7.3). A filmstrip é
um sprite: os quadros lado a lado numa imagem só, um pedido em vez de centenas. Ela
cobre a MESMA janela da onda (o corte com o respiro), e por isso a tela casa um
quadro com um instante pela conta `inicio + indice * passo`.

O plano mora aqui, antes do ffmpeg, porque é ele que segura o custo numa live longa:
o teto de quadros limita o sprite (o JPEG não passa de 65.535 px de largura) e o
passo mínimo não pede quadros mais juntos do que os quadros-chave que a extração lê.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

# Um quadro a cada 2 s: a extração lê só quadros-chave, e a live do YouTube tem um a
# cada 2 s. Mais junto que isso repetiria a mesma imagem.
PASSO_MINIMO_SEG = 2
# 240 × 160 px = 38.400 px de sprite, folgado no limite do JPEG. Na janela de 40 min
# dá um quadro a cada 10 s, o bastante para achar a troca de cena.
QUADROS_MAXIMOS = 240
# 16:9 em 160 × 90: nítido na faixa de 40 px de altura, mesmo em tela de alta densidade.
LARGURA_DO_QUADRO = 160
ALTURA_DO_QUADRO = 90


@dataclass(frozen=True)
class PlanoDaFaixa:
    """Quantos quadros o sprite tem, o tempo entre eles e o tamanho de cada um."""

    quantidade: int
    passo_seg: float
    largura: int = LARGURA_DO_QUADRO
    altura: int = ALTURA_DO_QUADRO


def planejar_faixa(duracao_seg: float) -> PlanoDaFaixa:
    """O plano da faixa para uma janela desta duração.

    Os quadros dividem a janela em partes iguais: `quantidade * passo` é a janela
    inteira. Janela vazia (duração zerada no banco) ainda leva um quadro, para a
    faixa não cair por um dado sujo.
    """
    duracao = max(0.0, duracao_seg)
    quantidade = max(1, min(QUADROS_MAXIMOS, math.floor(duracao / PASSO_MINIMO_SEG)))
    passo = duracao / quantidade if duracao > 0 else float(PASSO_MINIMO_SEG)
    return PlanoDaFaixa(quantidade=quantidade, passo_seg=passo)
