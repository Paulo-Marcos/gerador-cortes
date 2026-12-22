"""RN-53: o corte do Claude e o do Gemini que se sobrepõem viram um só (#568).

A live analisada pelas duas IAs recebia dois cortes do mesmo assunto quando os
inícios caíam em janelas diferentes de 30 s, e o operador os juntava à mão. Aqui
ficam as decisões da junção: quem se junta com quem, qual intervalo o corte
assume e quando ele não pode mais ser tocado.

Não confundir com `juncao_cortes` (D-575), o gesto do operador que emenda dois
cortes vizinhos. Aqui os dois tratam do mesmo trecho da live, e só um existe no
banco: o outro acabou de chegar da IA.

Puro: sem banco e sem I/O.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import get_args

from app.domain.compartilhado.provider_ia import ProviderIA
from app.domain.corte.riscados import intacta, riscados_gravados, riscados_pelo_operador
from app.domain.corte.segment_calculator import normalizar_desvio

# Quanto do MENOR dos dois cortes precisa cair dentro do outro. Escolha, não medida:
# cortes vizinhos que só dividem a frase de passagem ficam abaixo, e o corte curto que
# um modelo recortou de dentro do longo do outro dá 100%.
SOBREPOSICAO_MINIMA = 0.3

# Quem propôs o corte juntado, em `origem_analise`: "claude+gemini".
SEPARADOR_DE_MODELOS = "+"

_TOLERANCIA_BORDA_SEG = 0.002

# A foto da proposta grava 00:00:00 quando a IA não mandou o HMS (D-303): não é edição.
_HMS_VAZIO = frozenset({None, "", "00:00:00"})

# O que a própria análise e o que ela encadeia (transcrição e trechos) gravam no corte.
# Toda coluna FORA desta lista e da proposta precisa estar no valor de nascença: coluna
# nova já nasce protegida, sem ninguém lembrar de vir aqui.
_GRAVADOS_PELO_SISTEMA = frozenset(
    {
        "id",
        "projeto_id",
        "numero",
        "criado_em",
        "atualizado_em",
        "transcricao_corte",
        "transcricao_final",
        "transcricao_final_texto",
        "trechos_geracoes",
        "trechos_geracoes_log",
        # Conferidos à parte, marca a marca (`_trechos_mexidos`, `_alertas_mexidos`).
        "desvios",
        "desvios_riscados",
        "alertas_conferir",
    }
)
_COPIADOS_DA_PROPOSTA = (
    "titulo_proposto",
    "resumo",
    "tema_central",
    "justificativa",
    "inicio_hms",
    "fim_hms",
    "inicio_seg",
    "fim_seg",
    "frase_gancho_hms",
    "frase_gancho_texto",
    "contextualizacao",
    "score_json",
)


@dataclass(frozen=True)
class Proposta:
    """O corte que um modelo sugeriu, com as bordas já ancoradas na fala."""

    modelo: str
    inicio_seg: float
    fim_seg: float
    titulo: str = ""
    desvios: list[dict] = field(default_factory=list)

    def como_sugestao(self) -> dict:
        """O que o corte juntado guarda de cada modelo, só para apreciação."""
        return {
            "modelo": self.modelo,
            "inicio_seg": self.inicio_seg,
            "fim_seg": self.fim_seg,
            "titulo": self.titulo,
        }


def sobreposicao_seg(a: Proposta, b: Proposta) -> float:
    """Os segundos da live que os dois intervalos dividem; 0 quando não se tocam."""
    return max(0.0, min(a.fim_seg, b.fim_seg) - max(a.inicio_seg, b.inicio_seg))


def tratam_do_mesmo_trecho(a: Proposta, b: Proposta) -> bool:
    """RN-53: a sobreposição é grande o bastante para os dois serem um corte só?"""
    menor = min(a.fim_seg - a.inicio_seg, b.fim_seg - b.inicio_seg)
    return menor > 0 and sobreposicao_seg(a, b) / menor >= SOBREPOSICAO_MINIMA


def aceita_o_modelo(origem_do_corte: str | None, modelo: str) -> bool:
    """O corte veio da OUTRA IA? Do mesmo modelo não se junta, nem o que já tem os dois.

    Corte feito na mão ou de JSON colado também não: não é sugestão de um dos modelos.
    """
    return origem_do_corte in get_args(ProviderIA) and origem_do_corte != modelo


def casar(novas: Sequence[Proposta], existentes: Sequence[Proposta]) -> dict[int, int]:
    """Quem se junta com quem: {índice da nova: índice do existente}, um para um.

    Cada corte entra em um par só, e vence a maior sobreposição. Sem isso, um corte
    longo de um modelo ligaria dois do outro, cada um ligaria mais um, e a união em
    cadeia faria um corte do tamanho da live. O que sobra segue como corte próprio.
    """
    pares = sorted(
        (-sobreposicao_seg(nova, existente), i, j)
        for i, nova in enumerate(novas)
        for j, existente in enumerate(existentes)
        if tratam_do_mesmo_trecho(nova, existente)
    )
    casados: dict[int, int] = {}
    for _, i, j in pares:
        if i not in casados and j not in casados.values():
            casados[i] = j
    return casados


def unir(a: Proposta, b: Proposta) -> tuple[float, float]:
    """O intervalo do corte juntado: do começo mais cedo ao fim mais tarde.

    É o que o operador fazia à mão, e o lado seguro: encurtar é um arraste, e o que
    ficou de fora ninguém vê para trazer de volta.
    """
    return min(a.inicio_seg, b.inicio_seg), max(a.fim_seg, b.fim_seg)


def em_ordem(primeira: Proposta, segunda: Proposta) -> list[Proposta]:
    """As duas sempre na mesma ordem, qualquer que seja a IA que rodou antes."""
    return sorted((primeira, segunda), key=lambda p: p.modelo)


def foi_mexido(corte: Mapping, proposta: Mapping, padroes: Mapping) -> bool:
    """O operador já trabalhou neste corte? Então a junção não toca nele (RN-53).

    `corte` são as colunas, `proposta` a foto do que a IA propôs (D-303) e `padroes`
    o valor com que cada coluna nasce. Aprovar, renderizar, marcar Fire, ajustar borda,
    título ou trecho: tudo tira alguma coluna do lugar. Na dúvida, conta como mexido:
    o pior caso é voltar a ter dois cortes, como antes.
    """
    if any(not _mesmo_valor(corte.get(c), proposta.get(c)) for c in _COPIADOS_DA_PROPOSTA):
        return True
    decididos = padroes.keys() - _GRAVADOS_PELO_SISTEMA - set(_COPIADOS_DA_PROPOSTA)
    if any(corte.get(c) not in (None, padroes[c]) for c in decididos):
        return True
    return _trechos_mexidos(corte, proposta) or _alertas_mexidos(corte)


def _mesmo_valor(atual: object, proposto: object) -> bool:
    if isinstance(atual, int | float) and isinstance(proposto, int | float):
        return abs(atual - proposto) <= _TOLERANCIA_BORDA_SEG
    return (atual or "") == (proposto or "") or {atual, proposto} <= _HMS_VAZIO


def _trechos_mexidos(corte: Mapping, proposta: Mapping) -> bool:
    """Algum trecho a remover foi marcado, ajustado, riscado ou apagado à mão?"""
    if riscados_pelo_operador(riscados_gravados(corte.get("desvios_riscados"))):
        return True
    trechos = json.loads(corte.get("desvios") or "[]")
    propostos = json.loads(proposta.get("desvios") or "[]")
    rodadas = json.loads(corte.get("trechos_geracoes_log") or "[]")
    esperados = rodadas[-1]["total_apos"] if rodadas else len(propostos)
    if len(trechos) != esperados:
        return True
    da_proposta = {_bordas(d) for d in propostos}
    return any(not intacta(d) and _bordas(d) not in da_proposta for d in trechos)


def _bordas(desvio: dict) -> tuple:
    marca = normalizar_desvio(desvio)
    return marca.get("inicio_seg"), marca.get("fim_seg")


def _alertas_mexidos(corte: Mapping) -> bool:
    alertas = json.loads(corte.get("alertas_conferir") or "[]")
    return any(alerta.get("conferido") for alerta in alertas)
