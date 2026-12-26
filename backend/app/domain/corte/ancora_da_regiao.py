"""A região de layout segue o trecho da live em que foi marcada (RN-72).

A região é gravada no tempo do BRUTO, que é o vídeo que o operador vê ao marcá-la. O
bruto seguinte pode ter outros trechos: tirar um pedaço antes da região deixava o mesmo
segundo em cima de outro conteúdo. Aqui, na troca do bruto, ela vai do bruto antigo para
a live e da live para o bruto novo.

A âncora guarda o intervalo da live de cada região. Sem ela, a região cujo trecho saiu se
perderia, e a cortada ao meio voltaria pela metade quando o trecho voltasse. E como a
conta parte sempre da âncora, trocar o bruto muitas vezes não acumula arredondamento.

Módulo puro: só listas, dicts e números. Trecho é `(início, fim)` na live, na ordem em
que toca no bruto.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from app.domain.compartilhado.tempo_da_live import Trecho, para_bruto, para_live

# A tela regrava as regiões com uma casa decimal: até aqui, é a mesma região.
_MESMO_TEMPO_SEG = 0.06
# Perder menos que isto na ponta (um silêncio tirado) não merece aviso.
_PERDA_QUE_SE_AVISA_SEG = 1.0


@dataclass(frozen=True)
class RegiaoAncorada:
    """A região na live e onde ela aparece no bruto vigente (vazio = o trecho dela saiu)."""

    config: dict[str, Any]
    live: list[Trecho]
    visiveis: list[Trecho]


@dataclass(frozen=True)
class RegioesLevadas:
    regioes: list[dict[str, Any]]
    ancoradas: list[RegiaoAncorada] = field(default_factory=list)
    sumiram: int = 0
    encolheram: int = 0


def ancorar(
    regioes: list[dict[str, Any]], ancoradas: list[RegiaoAncorada], trechos: Sequence[Trecho]
) -> list[RegiaoAncorada]:
    """As regiões de agora presas à live, aproveitando a âncora das que não mudaram.

    A que o operador criou ou arrastou é presa pelo que ela cobre hoje. A que ele apagou
    não está em `regioes` e sai. A escondida, que ele nem via, continua guardada.
    """
    livres = list(regioes)
    resultado: list[RegiaoAncorada] = []
    for ancora in ancoradas:
        mesmas = _achar_as_mesmas(ancora, livres)
        if mesmas is None:
            continue
        for regiao in mesmas:
            livres.remove(regiao)
        config = _config(mesmas[0]) if mesmas else ancora.config
        resultado.append(RegiaoAncorada(config, ancora.live, [_tempos(r) for r in mesmas]))
    for regiao in livres:
        tempos = _tempos(regiao)
        resultado.append(RegiaoAncorada(_config(regiao), para_live(*tempos, trechos), [tempos]))
    return resultado


def levar_ao_novo_bruto(
    regioes: list[dict[str, Any]],
    ancoradas: list[RegiaoAncorada],
    antigos: Sequence[Trecho],
    novos: Sequence[Trecho],
) -> RegioesLevadas:
    """As regiões no tempo do bruto novo, com o que sumiu e o que encolheu na troca (RN-72)."""
    presas = ancorar(regioes, ancoradas, antigos)
    if list(antigos) == list(novos):
        return RegioesLevadas(regioes, presas)
    levadas, saida = [], []
    sumiram = encolheram = 0
    for presa in presas:
        visiveis = para_bruto(presa.live, novos)
        levadas.append(RegiaoAncorada(presa.config, presa.live, visiveis))
        saida += [{**presa.config, "inicio": ini, "fim": fim} for ini, fim in visiveis]
        if not presa.visiveis:
            continue
        if not visiveis:
            sumiram += 1
        elif (
            _perdido_nas_pontas(presa.live, novos) - _perdido_nas_pontas(presa.live, antigos)
            >= _PERDA_QUE_SE_AVISA_SEG
        ):
            encolheram += 1
    saida.sort(key=lambda r: (r["inicio"], r["fim"]))
    return RegioesLevadas(saida, levadas, sumiram, encolheram)


def _achar_as_mesmas(
    ancora: RegiaoAncorada, regioes: list[dict[str, Any]]
) -> list[dict[str, Any]] | None:
    """As regiões que são os pedaços visíveis desta âncora; `None` se algum mudou."""
    achadas: list[dict[str, Any]] = []
    for ini, fim in ancora.visiveis:
        mesma = next(
            (
                r
                for r in regioes
                if r not in achadas
                and abs(r["inicio"] - ini) <= _MESMO_TEMPO_SEG
                and abs(r["fim"] - fim) <= _MESMO_TEMPO_SEG
            ),
            None,
        )
        if mesma is None or (achadas and _config(mesma) != _config(achadas[0])):
            return None
        achadas.append(mesma)
    return achadas


def _tempos(regiao: dict[str, Any]) -> Trecho:
    return float(regiao["inicio"]), float(regiao["fim"])


def _config(regiao: dict[str, Any]) -> dict[str, Any]:
    return {chave: valor for chave, valor in regiao.items() if chave not in ("inicio", "fim")}


def _perdido_nas_pontas(live: list[Trecho], trechos: Sequence[Trecho]) -> float:
    """Quanto do começo e do fim da região não toca. O que sai do miolo não conta: a
    região continua cobrindo tudo o que ficou."""
    perdido = 0.0
    for ini, fim in live:
        ficou = [(max(ini, i), min(fim, f)) for i, f in trechos if min(fim, f) > max(ini, i)]
        if not ficou:
            perdido += fim - ini
        else:
            perdido += min(i for i, _ in ficou) - ini + fim - max(f for _, f in ficou)
    return perdido
