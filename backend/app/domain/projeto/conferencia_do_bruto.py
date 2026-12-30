"""O bruto corrigido ficou no tempo? (RN-56)

Mede boca e voz no próprio bruto, com o método da live. São minutos de fala, e não segundos
como no short: dá para medir, mas com folga menor que na live de horas. Por isso o resultado
tem três saídas, e a de "não deu para conferir" é a honesta quando falta sinal.

O que se compara é a sobra com o estado normal da câmera: o viés do método é do rosto, e
aparece igual no trecho certo e no corrigido. Na live inteira atrasada não há trecho certo, e
a sobra vai com o viés dentro.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from app.domain.projeto.sincronia_da_live import (
    DURACAO_DA_JANELA_SEG,
    JanelaMedida,
    _empilhar,
    _pico,
    passa_do_vies,
)

# O erro da medida nos rostos conferidos vai a ~130 ms: sobra menor que isto não se distingue.
NO_TEMPO_ATE_MS = 150
# Três minutos com rosto. Abaixo disso o pico da voz não se separa do acaso.
JANELAS_MINIMAS = 9
# Um bruto de uma hora não precisa de todas: o erro já não cai.
JANELAS_MAXIMAS = 45
_CONFIANCA_MINIMA = 3.5
# As duas metades têm de concordar em até dois quadros.
_ACORDO_MS = 67


class Situacao(StrEnum):
    CONFERINDO = "conferindo"
    NO_TEMPO = "no_tempo"
    FORA = "fora"
    NAO_DEU = "nao_deu"


@dataclass(frozen=True)
class Conferencia:
    """``sobra_ms > 0``: a boca ainda aparece depois da voz."""

    situacao: Situacao
    sobra_ms: int = 0


def listar_janelas_do_bruto(corrigidos: list[tuple[float, float]]) -> list[float]:
    """Onde medir: janelas seguidas de 20 s em cada pedaço corrigido, no tempo do bruto."""
    instantes = []
    for inicio, fim in corrigidos:
        cabem = int((fim - inicio) // DURACAO_DA_JANELA_SEG)
        instantes += [inicio + i * DURACAO_DA_JANELA_SEG for i in range(cabem)]
    if len(instantes) <= JANELAS_MAXIMAS:
        return instantes
    passo = len(instantes) / JANELAS_MAXIMAS
    return [instantes[int(i * passo)] for i in range(JANELAS_MAXIMAS)]


def avaliar(janelas: list[JanelaMedida], atraso_normal_ms: int | None) -> Conferencia:
    """O que sobrou de atraso no bruto, ou `NAO_DEU` se o sinal não se sustenta.

    Um pico forte aparece ao acaso em 7 de cada 100 brutos só com ruído. Exigir que as
    janelas pares e as ímpares digam o mesmo derruba isso para 2, e quase não perde bruto com
    fala de verdade.
    """
    if len(janelas) < JANELAS_MINIMAS:
        return Conferencia(Situacao.NAO_DEU)
    curvas = [j.curva for j in janelas]
    lag_ms, forca = _pico(_empilhar(curvas))
    metades = [_pico(_empilhar(curvas[i::2]))[0] for i in (0, 1)]
    concordam = all(abs(metade - lag_ms) <= _ACORDO_MS for metade in metades)
    if forca < _CONFIANCA_MINIMA or not concordam:
        return Conferencia(Situacao.NAO_DEU)
    vies_ms = 0 if atraso_normal_ms is None or passa_do_vies(atraso_normal_ms) else atraso_normal_ms
    sobra_ms = round(-lag_ms) - vies_ms
    no_tempo = abs(sobra_ms) <= NO_TEMPO_ATE_MS
    return Conferencia(Situacao.NO_TEMPO if no_tempo else Situacao.FORA, sobra_ms)


def achar_trecho_com_fala(janelas: list[JanelaMedida]) -> float | None:
    """A janela em que boca e voz mais andam juntas: a melhor para conferir de ouvido."""
    if not janelas:
        return None
    return max(janelas, key=lambda j: max(j.curva)).inicio_seg
