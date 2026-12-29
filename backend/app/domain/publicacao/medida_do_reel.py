"""As views de cada Reel na mesma idade (RN-87).

O YouTube responde "quantas views nos primeiros 28 dias" a qualquer momento. O Instagram
só diz o total de agora, e comparar o total de um Reel de um mês com o de um de três dias
mede a idade, não o horário. Por isso o app anota o total uma vez por dia e calcula, das
duas anotações em volta, quanto cada Reel tinha ao completar a mesma idade.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta

IDADE_DA_MEDIDA = timedelta(days=7)
# Passa da idade da medida de propósito: guardar até 30 dias deixa trocá-la sem perder nada.
ACOMPANHAR_POR = timedelta(days=30)
# Com o app fechado por mais tempo que isto em volta da idade, o valor seria palpite.
MAIOR_INTERVALO = timedelta(days=3)
# Abaixo de um dia inteiro, para a rodada de amanhã à mesma hora não ser pulada por minutos.
INTERVALO_ENTRE_LEITURAS = timedelta(hours=20)


@dataclass(frozen=True)
class Leitura:
    lido_em: datetime
    views: int


def precisa_ler(publicado_em: datetime, ultima: datetime | None, agora: datetime) -> bool:
    """O Reel ainda é acompanhado e não foi lido hoje?"""
    if agora - publicado_em > ACOMPANHAR_POR:
        return False
    return ultima is None or agora - ultima >= INTERVALO_ENTRE_LEITURAS


def _vizinhas(alvo: datetime, leituras: Iterable[Leitura]) -> tuple[Leitura | None, Leitura | None]:
    """A última leitura até `alvo` e a primeira a partir dele."""
    em_ordem = sorted(leituras, key=lambda leitura: leitura.lido_em)
    antes = [leitura for leitura in em_ordem if leitura.lido_em <= alvo]
    depois = [leitura for leitura in em_ordem if leitura.lido_em >= alvo]
    return (antes[-1] if antes else None), (depois[0] if depois else None)


def views_na_idade(
    publicado_em: datetime, leituras: Iterable[Leitura], idade: timedelta = IDADE_DA_MEDIDA
) -> int | None:
    """Quantas views o Reel tinha ao completar `idade`, ou `None` quando fica sem medida.

    O app não abre todo dia, então quase nunca há leitura na hora exata. O valor sai em
    linha reta entre a última leitura antes e a primeira depois, só se as duas estiverem a
    até `MAIOR_INTERVALO` uma da outra. Fora disso (app fechado por mais tempo, Reel que já
    era velho na primeira leitura) não há medida: um número estimado passaria por medido.
    """
    alvo = publicado_em + idade
    antes, depois = _vizinhas(alvo, leituras)
    if antes is None or depois is None:
        return None
    intervalo = depois.lido_em - antes.lido_em
    if intervalo > MAIOR_INTERVALO:
        return None
    if not intervalo:
        return antes.views
    fracao = (alvo - antes.lido_em) / intervalo
    return round(antes.views + (depois.views - antes.views) * fracao)


def ainda_pode_medir(publicado_em: datetime, leituras: Iterable[Leitura], agora: datetime) -> bool:
    """Falta só o tempo passar, ou a medida deste Reel já se perdeu?"""
    alvo = publicado_em + IDADE_DA_MEDIDA
    if agora < alvo:
        return True
    antes, depois = _vizinhas(alvo, leituras)
    return antes is not None and depois is None and agora - antes.lido_em <= MAIOR_INTERVALO
