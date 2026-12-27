"""O short segue o trecho da live em que foi marcado (RN-73).

A janela do short é gravada no tempo do BRUTO, e cada fatia da colagem também. Aqui, na
troca do bruto, cada fatia vai do bruto antigo para a live e da live para o novo, na ordem
que o operador montou. A âncora guarda a fatia na live: a que perdeu o trecho volta com
ele, e a conta parte sempre dela, sem acumular arredondamento.

Módulo puro: janelas e trechos são listas de `(início, fim)`.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.compartilhado.tempo_da_live import (
    Trecho,
    encostar_nas_emendas,
    para_bruto,
    para_live,
)

# A régua regrava a janela com duas casas decimais: até aqui, é a mesma janela.
_MESMO_TEMPO_SEG = 0.06
# Um pedaço contínuo menor que isto é ajuste de borda, não fala removida.
_REMOVIDO_QUE_SE_AVISA_SEG = 0.3


@dataclass(frozen=True)
class FatiaNaLive:
    """A fatia na live e onde ela toca no bruto vigente (vazio = o trecho dela saiu)."""

    live: list[Trecho]
    visiveis: list[Trecho]


@dataclass(frozen=True)
class JanelaLevada:
    janelas: list[Trecho]
    fatias: list[FatiaNaLive]


def levar_ao_novo_bruto(
    janelas: Sequence[Trecho],
    fatias: Sequence[FatiaNaLive],
    antigos: Sequence[Trecho],
    novos: Sequence[Trecho],
) -> JanelaLevada:
    """As janelas do short no tempo do bruto novo. Nenhuma = o trecho todo saiu do corte.

    Exemplo:
        >>> levar_ao_novo_bruto([(40, 60)], [], [(0, 100)], [(0, 10), (20, 100)]).janelas
        [(30, 50)]
    """
    presas = _prender(janelas, fatias, antigos)
    if list(antigos) == list(novos):
        return JanelaLevada(list(janelas), presas)
    postas = encostar_nas_emendas([para_bruto(p.live, novos) for p in presas], novos)
    levadas = [
        FatiaNaLive(presa.live, visiveis) for presa, visiveis in zip(presas, postas, strict=True)
    ]
    return JanelaLevada([v for fatia in levadas for v in fatia.visiveis], levadas)


def tem_removido(video: Sequence[Trecho], trechos: Sequence[Trecho]) -> bool:
    """O vídeo pronto mostra fala que já não está no corte?

    Exemplo:
        >>> tem_removido([(40.0, 60.0)], [(0.0, 45.0), (50.0, 100.0)])
        True
        >>> tem_removido([(40.0, 60.0)], [(30.0, 100.0)])
        False
    """
    for ini, fim in video:
        visto = ini
        for comeca, acaba in sorted(trechos):
            if acaba <= visto or comeca >= fim:
                continue
            if comeca - visto >= _REMOVIDO_QUE_SE_AVISA_SEG:
                return True
            visto = acaba
        if fim - visto >= _REMOVIDO_QUE_SE_AVISA_SEG:
            return True
    return False


def mostra(video: Sequence[Trecho], ponto: float) -> bool:
    """O vídeo mostra este ponto da live? Colado na borda, sim: o quadro é o mesmo.

    Exemplo:
        >>> mostra([(40.0, 45.0), (50.0, 60.0)], 47.0)
        False
    """
    folga = _REMOVIDO_QUE_SE_AVISA_SEG
    return any(ini - folga < ponto < fim + folga for ini, fim in video)


def onde_estava(fatias: Sequence[FatiaNaLive], novos: Sequence[Trecho]) -> float:
    """O ponto do bruto novo em que o short removido tocaria: onde a régua o mostra."""
    if not fatias or not fatias[0].live:
        return 0.0
    instante, ponto, acumulado = fatias[0].live[0][0], 0.0, 0.0
    for comeca, acaba in novos:
        if comeca <= instante:
            ponto = acumulado + min(instante, acaba) - comeca
        acumulado += acaba - comeca
    return round(ponto, 3)


def _prender(
    janelas: Sequence[Trecho], fatias: Sequence[FatiaNaLive], trechos: Sequence[Trecho]
) -> list[FatiaNaLive]:
    """A âncora que vale: a guardada se a janela não mudou; a que o operador remarcou é
    presa pelo que ela cobre hoje."""
    guardadas = [visivel for fatia in fatias for visivel in fatia.visiveis]
    if fatias and _iguais(guardadas, janelas):
        return list(fatias)
    return [FatiaNaLive(para_live(ini, fim, trechos), [(ini, fim)]) for ini, fim in janelas]


def _iguais(umas: Sequence[Trecho], outras: Sequence[Trecho]) -> bool:
    return len(umas) == len(outras) and all(
        abs(a - c) <= _MESMO_TEMPO_SEG and abs(b - d) <= _MESMO_TEMPO_SEG
        for (a, b), (c, d) in zip(umas, outras, strict=True)
    )
