"""A regra do lote: PRs prontos entram juntos, por rebase, sem um esperar o outro.

O `AGENTS.md` traz o resumo e o `docs/processo-de-trabalho.md`, o detalhe. Um agente que
lê só o resumo não pode juntar um PR em desenvolvimento nem o da release: este último
ficaria sem CI no próprio commit, e a tag seria recusada.
"""

from pathlib import Path

import pytest

_RAIZ = Path(__file__).resolve().parents[2]


def _regra(caminho: str, comeco: str, fim: str) -> str:
    texto = " ".join((_RAIZ / caminho).read_text(encoding="utf-8").split())
    assert comeco in texto, f"{caminho} não traz a regra do lote"
    return texto.split(comeco, 1)[1].split(fim, 1)[0]


_NO_RESUMO = ("AGENTS.md", "**Lote:**", "O check `Auditoria")
_NO_DETALHE = ("docs/processo-de-trabalho.md", "**Lote:", "**Sessão na nuvem")


@pytest.mark.parametrize(
    "regra", [pytest.param(_NO_RESUMO, id="resumo"), pytest.param(_NO_DETALHE, id="detalhe")]
)
def test_os_dois_documentos_dizem_a_mesma_regra(regra):
    texto = _regra(*regra).lower()

    for parte in ("rebase and merge", "um commit por pr", "na hora", "auditoria"):
        assert parte in texto


# A frase inteira, com o "nunca": só a palavra "release" passaria com a regra invertida.
@pytest.mark.parametrize(
    ("regra", "proibicao"),
    [
        (_NO_RESUMO, "nunca um PR em desenvolvimento nem o da release"),
        (_NO_DETALHE, "PR em desenvolvimento nunca entra"),
        (_NO_DETALHE, "**O PR da release nunca entra em lote.**"),
    ],
)
def test_o_que_nunca_entra_no_lote(regra, proibicao):
    assert proibicao in _regra(*regra)


def test_pr_sozinho_segue_por_squash():
    assert "o merge é squash" in (_RAIZ / "AGENTS.md").read_text(encoding="utf-8")
    assert "sozinho segue por squash" in _regra(*_NO_DETALHE)
