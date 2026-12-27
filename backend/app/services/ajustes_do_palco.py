"""O que se perde quando um corte deixa de seguir o palco que escolheu (RN-81).

Escolher um preset grava no corte os componentes dele (D-960), e o operador pode mudá-los
depois só naquele corte. Voltar a herdar, ou apagar o preset, solta tudo. Aqui se separa o
que veio do preset do que foi feito à mão, para a tela perguntar só quando há o que perder.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from app.domain.canal import palco_do_escopo
from app.models import Corte
from app.services import escolha_do_palco, palco_componentes


def ajustes_a_mao(corte: Corte, componentes_do_preset: Mapping[str, Any]) -> list[str]:
    """Os nomes do que vale no corte e difere do preset; vazio = soltar não perde nada.

    Compara o que VALE, e não o que está gravado: o corte guarda só a diferença para o canal,
    e desfazer nele uma escolha do preset não deixa nada gravado.
    """
    acima = palco_do_escopo.aplicar(
        palco_componentes.ler_do_canal(),
        escolha_do_palco.ler("projeto", corte.projeto_id, "short"),
    )
    no_corte = palco_do_escopo.aplicar(acima, escolha_do_palco.ler("corte", corte.id, "short"))
    do_preset = palco_do_escopo.aplicar(acima, dict(componentes_do_preset))
    diferenca = palco_do_escopo.diferenca(do_preset.para_dict(), no_corte.para_dict())
    return palco_do_escopo.nomes_no_short(diferenca)


def quem_segue(
    cortes: Sequence[Corte], lives: int, canal: bool, componentes: Mapping[str, Any]
) -> dict:
    """Quantos passam a herdar se o preset for apagado, e quantos cortes perdem ajuste."""
    return {
        "cortes": len(cortes),
        "cortes_com_ajustes": sum(1 for c in cortes if ajustes_a_mao(c, componentes)),
        "lives": lives,
        "canal": canal,
    }
