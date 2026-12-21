"""D-1311: o pedido fixo à subagente traz tudo o que o relatório precisa.

A primeira auditoria do PR desta demanda achou a lacuna: a regra manda postar
o relatório "como veio", mas o pedido não pedia a linha do modelo nem o
marcador com o SHA, e sem o marcador o check `Auditoria registrada` não
acende. Se o pedido não pedir, a autora teria de completar o relatório, que é
o que a regra proíbe.
"""

from __future__ import annotations

import re
from pathlib import Path

_PROCESSO = Path(__file__).resolve().parents[2] / "docs" / "processo-de-trabalho.md"


def _pedido_fixo() -> str:
    texto = re.sub(r"\s+", " ", _PROCESSO.read_text(encoding="utf-8"))
    achado = re.search(r'o pedido fixo \*"(.+?)"\*', texto)
    assert achado, "o piloto perdeu o pedido fixo à subagente"
    return achado.group(1)


def test_o_pedido_fixo_pede_o_head_o_modelo_e_o_marcador() -> None:
    pedido = _pedido_fixo()
    assert "head `<sha>`" in pedido
    assert "com o modelo e 'contexto limpo'" in pedido
    assert "`<!-- auditoria-aprovada sha=<sha> -->`" in pedido
    assert "se reprovar, sem o marcador" in pedido
