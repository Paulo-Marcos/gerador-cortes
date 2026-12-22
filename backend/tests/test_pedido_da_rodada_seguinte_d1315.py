"""D-1315: a rodada seguinte da auditoria diz de que head partir.

Na segunda rodada do #573, a subagente só auditou o delta porque o pedido
trouxe, por fora do texto fixo, o head da rodada anterior. Sem esse SHA a
`pr-audit` não tem de onde partir e refaz a auditoria inteira: mais lenta, e
num PC que outras auditorias também carregam.
"""

from __future__ import annotations

import re
from pathlib import Path

_PROCESSO = Path(__file__).resolve().parents[2] / "docs" / "processo-de-trabalho.md"


def test_a_rodada_seguinte_pede_o_delta_a_partir_do_head_anterior() -> None:
    texto = re.sub(r"\s+", " ", _PROCESSO.read_text(encoding="utf-8"))
    achado = re.search(r'o pedido fixo acrescenta \*"(.+?)"\*', texto)
    assert achado, "o piloto perdeu o acréscimo da rodada seguinte"
    acrescimo = achado.group(1)
    assert "auditou o head `<sha-anterior>`" in acrescimo
    assert "audite o delta" in acrescimo
