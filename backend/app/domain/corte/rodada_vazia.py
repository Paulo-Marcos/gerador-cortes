"""A rodada de trechos que voltou vazia: quando avisar e de quem ela foi (RN-50, issue #577).

Lista vazia é resposta válida da IA, então isto nunca vira erro. Mas num corte longo ela é
suspeita, e o outro provedor costuma achar o que o primeiro não viu: a tela precisa saber
quem já tentou, para oferecer só quem falta.

Puro: sem banco e sem I/O.
"""

from __future__ import annotations

from app.domain.compartilhado.provider_ia import ProviderIA

# Até aqui, um corte sem nada a remover é comum.
DURACAO_MINIMA_DO_AVISO_SEG = 300.0


def provedores_sem_trechos(log: list, janela_seg: float) -> list[ProviderIA]:
    """Quem fez as rodadas vazias seguidas no fim do log, a mais recente primeiro.

    `janela_seg` é o fim menos o início, e não a duração líquida (RN-07): a IA lê a fala da
    janela inteira. Vazio quer dizer "nada a avisar": corte de até 5 min, última rodada com
    trechos, ou rodada anterior à marca `vazia`, que não diz o que a IA respondeu.
    """
    if janela_seg <= DURACAO_MINIMA_DO_AVISO_SEG:
        return []
    provedores: list[ProviderIA] = []
    for rodada in reversed(log):
        if not isinstance(rodada, dict) or not rodada.get("vazia"):
            break
        provedor = rodada.get("provedor")
        if provedor in ("claude", "gemini") and provedor not in provedores:
            provedores.append(provedor)
    return provedores
