"""Os horários que cada rede deveria usar, e de onde vem a sugestão (RN-86).

A evidência mais forte manda: o desempenho do próprio canal, depois a grade do público
que o operador gravou, a de fábrica (só no YouTube, onde foi lida) e os estudos externos. O
desempenho corrige a de baixo em vez
de substituí-la, porque só fala das horas que o canal já usou.

Sugere, nunca aplica. Sem I/O.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum

from app.domain.publicacao.desempenho_por_horario import DesempenhoPorHorario, Situacao
from app.domain.publicacao.escalonamento import (
    HORAS_DO_DIA,
    FaixaDoPublico,
    Intensidade,
    ParametrosDoDestino,
)

PASSO_MIN = 30
# Abaixo de 90 minutos os vídeos do canal disputam a mesma audiência; de 3 horas em diante
# espaçar mais só os empurraria para fora do melhor trecho do dia.
ESPACO_DESEJADO_MIN = 90
ESPACO_MAXIMO_MIN = 180
# Duas filas na mesma conta: um post de uma não sai colado no da outra.
DISTANCIA_DA_OUTRA_FILA_MIN = 60

_PESO = {Intensidade.FORTE: 2, Intensidade.MEDIO: 1, Intensidade.FRACO: 0}
_PESO_ACIMA = 3


class Origem(StrEnum):
    CANAL = "canal"
    GRADE = "grade"
    GRADE_PADRAO = "grade_padrao"
    ESTUDOS = "estudos"


@dataclass(frozen=True)
class SugestaoDeHorarios:
    parametros: ParametrosDoDestino
    origem: Origem


def sugerir_horarios(
    atual: ParametrosDoDestino,
    *,
    estudo: Sequence[FaixaDoPublico],
    grade: Sequence[FaixaDoPublico] | None = None,
    grade_padrao: Sequence[FaixaDoPublico] | None = None,
    desempenho: DesempenhoPorHorario | None = None,
    outra_fila: ParametrosDoDestino | None = None,
) -> SugestaoDeHorarios:
    """A mesma quantidade por dia de hoje, um item por vez, nas melhores horas.

    `grade` é a que o canal gravou, nula se nunca gravou; `grade_padrao`, a de fábrica, nula
    na rede em que ela não vale. `outra_fila` é o ritmo da fila que divide a conta com esta.
    """
    if grade is not None:
        origem, faixas = Origem.GRADE, grade
    elif grade_padrao is not None:
        origem, faixas = Origem.GRADE_PADRAO, grade_padrao
    else:
        origem, faixas = Origem.ESTUDOS, estudo
    pesos = _pesos_por_hora(faixas, atual.dias_ativos)
    if desempenho and _corrigir_pelo_canal(pesos, desempenho, len(atual.dias_ativos)):
        origem = Origem.CANAL
    ocupados = _minutos_do_dia(outra_fila) if outra_fila else []
    livres = {
        minuto: pesos[minuto // 60]
        for minuto in range(0, HORAS_DO_DIA * 60, PASSO_MIN)
        if all(abs(minuto - o) >= DISTANCIA_DA_OUTRA_FILA_MIN for o in ocupados)
    }
    por_dia = min(atual.teto_por_dia, len(atual.blocos) * atual.itens_por_bloco)
    minutos = _escolher(livres, por_dia)
    espacos = [b - a for a, b in zip(minutos, minutos[1:], strict=False)]
    parametros = ParametrosDoDestino(
        blocos=tuple(f"{m // 60:02d}:{m % 60:02d}" for m in minutos),
        itens_por_bloco=1,
        teto_por_dia=len(minutos),
        intervalo_minimo_min=min(espacos, default=atual.intervalo_minimo_min),
        dias_ativos=atual.dias_ativos,
    )
    return SugestaoDeHorarios(parametros, origem)


def _pesos_por_hora(faixas: Iterable[FaixaDoPublico], dias: frozenset[int]) -> list[int]:
    """A força de cada hora somada nos dias ativos; hora que a faixa não cobre vale zero."""
    pesos = [0] * HORAS_DO_DIA
    for faixa in faixas:
        if faixa.dia in dias:
            for hora in range(faixa.inicio, faixa.fim):
                pesos[hora] += _PESO[faixa.intensidade]
    return pesos


def _corrigir_pelo_canal(pesos: list[int], desempenho: DesempenhoPorHorario, dias: int) -> bool:
    """Põe no topo a hora que rendeu acima e tira a que rendeu abaixo; diz se mudou algo.

    Na faixa de várias horas, só as que tiveram vídeo: nunca usada não vira boa nem ruim.
    """
    novo = {Situacao.ACIMA: _PESO_ACIMA * dias, Situacao.ABAIXO: 0}
    conclusivas = [f for f in desempenho.horas if f.resultado.situacao in novo]
    for faixa in conclusivas:
        for hora in faixa.horas_usadas:
            pesos[hora] = novo[faixa.resultado.situacao]
    return bool(conclusivas)


def _escolher(livres: dict[int, int], quantidade: int) -> list[int]:
    """As horas mais fortes que cabem com o espaço desejado, o mais espalhadas que der.

    A hora de peso zero e o espaço menor só entram quando a quantidade não cabe sem eles.
    """
    uteis = {minuto: peso for minuto, peso in livres.items() if peso}
    for candidatos in (uteis, livres):
        for espaco in range(ESPACO_DESEJADO_MIN, 0, -PASSO_MIN):
            escolha = _melhor_conjunto(candidatos, quantidade, espaco)
            if escolha:
                return _espalhar(candidatos, escolha, espaco)
    return sorted(livres)


def _espalhar(candidatos: dict[int, int], escolha: list[int], espaco: int) -> list[int]:
    """O maior espaço que não custa nenhuma hora forte."""
    forca = sum(candidatos[m] for m in escolha)
    for maior in range(ESPACO_MAXIMO_MIN, espaco, -PASSO_MIN):
        outra = _melhor_conjunto(candidatos, len(escolha), maior)
        if outra and sum(candidatos[m] for m in outra) == forca:
            return outra
    return escolha


def _melhor_conjunto(candidatos: dict[int, int], quantidade: int, espaco: int) -> list[int] | None:
    """O conjunto de maior força; no empate, o mais perto do meio das horas mais fortes."""
    minutos = sorted(candidatos)
    if not minutos:
        return None
    topo = max(candidatos.values())
    fortes = [m for m in minutos if candidatos[m] == topo]
    centro = (fortes[0] + fortes[-1]) / 2
    # melhor[k]: a melhor escolha de k horas entre os minutos já vistos.
    vistos: list[list[tuple[int, float, list[int]] | None]] = []
    for i, minuto in enumerate(minutos):
        anterior = vistos[i - 1] if i else [(0, 0.0, []), *[None] * quantidade]
        cabe = max((j for j in range(i) if minuto - minutos[j] >= espaco), default=None)
        base = vistos[cabe] if cabe is not None else [(0, 0.0, []), *[None] * quantidade]
        linha = list(anterior)
        for k in range(1, quantidade + 1):
            antes, sem_este = base[k - 1], linha[k]
            if antes is None:
                continue
            com_este = (
                antes[0] + candidatos[minuto],
                antes[1] - abs(minuto - centro),
                [*antes[2], minuto],
            )
            if sem_este is None or com_este[:2] > sem_este[:2]:
                linha[k] = com_este
        vistos.append(linha)
    final = vistos[-1][quantidade]
    return final[2] if final else None


def _minutos_do_dia(ritmo: ParametrosDoDestino) -> list[int]:
    """Os minutos do dia em que a fila posta: cada bloco e os itens que saem depois dele."""
    minutos = []
    for bloco in ritmo.blocos:
        horas, resto = bloco.split(":")
        comeco = int(horas) * 60 + int(resto)
        minutos += [comeco + k * ritmo.intervalo_minimo_min for k in range(ritmo.itens_por_bloco)]
    return minutos[: ritmo.teto_por_dia]
