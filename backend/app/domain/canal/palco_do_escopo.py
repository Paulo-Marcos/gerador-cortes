"""O palco escolhido para um projeto ou um corte, por tipo de vídeo (D-923).

O palco GLOBAL é o do canal (tela de Canais). No modal de posição do pós (o
horizontal) e no do short, o operador ajusta o palco só daquele corte ou
daquele projeto — estilo, fundo, cabeçalho, placa, cards, janelas do short —
sem mexer no canal. Cada tipo tem a sua escolha: o que se ajusta no modal do
horizontal não vaza para o short, e vice-versa.

Cascata: o corte vence o projeto, que vence o canal. Parcial (RN-10): o escopo
guarda só o que difere do nível de cima; a chave ausente é a herança.

No short, a live e o canal podem apontar um preset de palco (RN-81). Os componentes
dele entram na cascata logo acima do nível que o apontou, sem gravar nada.

Sem I/O.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from app.domain.canal.palco_componentes import PalcoComponentes, mesclar
from app.domain.compartilhado.erros import PedidoInvalido

logger = logging.getLogger(__name__)

TIPOS = ("horizontal", "short")


@dataclass(frozen=True)
class PalcoHerdado:
    """Os componentes do preset de palco que o corte herda, e o nível que o apontou."""

    escopo: str
    componentes: dict[str, Any]


def degraus(
    do_projeto: dict[str, Any], do_corte: dict[str, Any], herdado: PalcoHerdado | None = None
) -> list[dict[str, Any]]:
    """As escolhas a aplicar sobre o canal, da mais geral à mais específica.

    Exemplos:
        >>> degraus({"p": 1}, {"c": 1})
        [{'p': 1}, {'c': 1}]
        >>> degraus({"p": 1}, {}, PalcoHerdado("canal", {"preset": 1}))
        [{'preset': 1}, {'p': 1}]
        >>> degraus({"p": 1}, {"c": 1}, PalcoHerdado("projeto", {"preset": 1}))
        [{'p': 1}, {'preset': 1}, {'c': 1}]
    """
    da_live = herdado is not None and herdado.escopo == "projeto"
    preset = herdado.componentes if herdado else {}
    ordem = [do_projeto, preset, do_corte] if da_live else [preset, do_projeto, do_corte]
    return [escolha for escolha in ordem if escolha]


def normalizar(dados: Any) -> dict[str, dict[str, Any]]:
    """O que um escopo escolheu, por tipo (o resto é herança).

    Exemplos:
        >>> normalizar({"horizontal": {"estilo": "limpo"}, "short": {}, "outro": {"x": 1}})
        {'horizontal': {'estilo': 'limpo'}}
        >>> normalizar(None)
        {}
    """
    if not isinstance(dados, dict):
        return {}
    return {
        tipo: dados[tipo] for tipo in TIPOS if isinstance(dados.get(tipo), dict) and dados[tipo]
    }


def aplicar(componentes: PalcoComponentes, *parciais: dict[str, Any]) -> PalcoComponentes:
    """Os componentes com as escolhas dos escopos por cima, na ordem dada.

    Uma escolha gravada que deixou de valer (um estilo que sumiu) é ignorada:
    um registro antigo não pode derrubar um render.

    Exemplos:
        >>> from app.domain.canal.palco_componentes import PADRAO
        >>> aplicar(PADRAO, {"estilo": "limpo"}, {"fundo": "linho"}).fundo
        'linho'
        >>> aplicar(PADRAO, {"estilo": "limpo"}, {"estilo": "atual"}).estilo
        'atual'
        >>> aplicar(PADRAO, {"estilo": "neon"}).estilo
        'atual'
    """
    for parcial in parciais:
        try:
            componentes = mesclar(componentes, parcial)
        except PedidoInvalido:
            logger.warning("[Palco] escolha de escopo invalida ignorada: %s", parcial)
    return componentes


# Dicionários que valem inteiros: uma posição ou a caixa do card (D-941) pela
# metade não significam nada, então a diferença os grava completos.
_VALORES_INTEIROS = ("posicao", "posicao_short", "zona_no_cheio")


def diferenca(base: dict[str, Any], novo: dict[str, Any]) -> dict[str, Any]:
    """Só o que `novo` muda em relação a `base` (é o que o escopo grava).

    Exemplos:
        >>> diferenca({"estilo": "atual", "placa": {"ativo": True, "escala": 1.0}},
        ...           {"estilo": "atual", "placa": {"ativo": False, "escala": 1.0}})
        {'placa': {'ativo': False}}
        >>> diferenca({"fundo": "linho"}, {"fundo": "linho"})
        {}
    """
    saida: dict[str, Any] = {}
    for chave, valor in novo.items():
        anterior = base.get(chave)
        if (
            isinstance(valor, dict)
            and isinstance(anterior, dict)
            and chave not in _VALORES_INTEIROS
        ):
            interna = diferenca(anterior, valor)
            if interna:
                saida[chave] = interna
        elif valor != anterior:
            saida[chave] = valor
    return saida


# O nome que o operador lê, na ordem em que se conta. O que só existe no horizontal fica de fora.
_NOMES_DO_CABECALHO = {
    "nome": "nome",
    "mostrar_nome": "nome",
    "handle": "@",
    "mostrar_handle": "@",
    "mostrar_imagem": "imagem",
    "ativo": "cabeçalho",
    "escala": "cabeçalho",
    "posicao_short": "cabeçalho",
}
_NOMES = {
    "contorno_short": "contorno",
    "fundo_short": "fundo",
    "fundo": "fundo",
    "estilo_da_legenda": "estilo da legenda",
    "estilo": "estilo",
}


def nomes_no_short(diferenca_do_palco: dict[str, Any]) -> list[str]:
    """O que uma diferença muda no short, sem repetir.

    Exemplos:
        >>> nomes_no_short({"contorno_short": 0, "cabecalho": {"nome": "X", "mostrar_nome": True}})
        ['nome', 'contorno']
        >>> nomes_no_short({"placa": {"ativo": False}})
        []
    """
    cabecalho = diferenca_do_palco.get("cabecalho", {})
    nomes = [nome for campo, nome in _NOMES_DO_CABECALHO.items() if campo in cabecalho]
    nomes += [nome for campo, nome in _NOMES.items() if campo in diferenca_do_palco]
    return list(dict.fromkeys(nomes))


def origem(
    do_projeto: dict[str, Any], do_corte: dict[str, Any], herdado: PalcoHerdado | None = None
) -> str:
    """De onde vem o palco que vale: do corte, do projeto ou do canal.

    Exemplos:
        >>> origem({}, {"estilo": "limpo"})
        'corte'
        >>> origem({"placa": {"ativo": False}}, {})
        'projeto'
        >>> origem({}, {})
        'canal'
        >>> origem({}, {}, PalcoHerdado("projeto", {"estilo": "limpo"}))
        'projeto'
    """
    if do_corte:
        return "corte"
    if do_projeto or (herdado and herdado.escopo == "projeto"):
        return "projeto"
    return "canal"
