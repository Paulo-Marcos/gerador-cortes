"""D-1311: no piloto da nuvem, a própria sessão chama a auditoria.

A D-1268 mandava uma segunda sessão auditar o PR da nuvem, e isso dependia de
o Paulo abrir essa sessão à mão. Agora a sessão autora chama uma subagente de
contexto limpo, com pedido fixo e uma tentativa por head. O `AGENTS.md` e o
`docs/processo-de-trabalho.md` precisam dizer a mesma coisa: um agente que lê
só o `AGENTS.md` não pode sair procurando "outra sessão".
"""

from __future__ import annotations

from pathlib import Path

_RAIZ = Path(__file__).resolve().parents[2]


def _ler(relativo: str) -> str:
    return (_RAIZ / relativo).read_text(encoding="utf-8")


def _secao_do_piloto() -> str:
    texto = _ler("docs/processo-de-trabalho.md")
    inicio = texto.index("**Sessão na nuvem: piloto sem o Guia")
    fim = texto.index("Demanda que nasce no PC continua no Guia", inicio)
    return texto[inicio:fim]


def test_o_piloto_manda_a_propria_sessao_chamar_a_subagente() -> None:
    piloto = _secao_do_piloto()
    assert "subagente em Opus, de contexto limpo" in piloto
    assert "Uma tentativa por head" in piloto
    assert "aprovado ou reprovado" in piloto
    assert "Uma segunda sessão" not in piloto


def test_o_agents_nao_manda_mais_procurar_outra_sessao() -> None:
    agents = _ler("AGENTS.md")
    assert "outra sessão" not in agents
    assert agents.count("subagente de contexto limpo") == 2
