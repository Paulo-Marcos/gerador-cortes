"""A demanda da nuvem usa o número do GitHub, e o resto do fluxo o aceita (D-1268).

No piloto, a sessão na nuvem não vê o contador do Guia: a demanda é o PR `#N`,
o commit leva a área no escopo (o squash acrescenta o ` (#N)`) e o fragmento do
changelog se chama `PR-<N>.<categoria>.md`. Se o hook de commit, a release ou a
tela de Novidades recusassem essa forma, o piloto quebraria no merge ou na
release, longe de quem a escreveu.
"""

import importlib.util
from pathlib import Path

import pytest
from app.domain.novidades.changelog import ler_fragmentos

_BIN = Path(__file__).resolve().parents[2] / "bin"


def _carregar(nome: str):
    spec = importlib.util.spec_from_file_location(nome, _BIN / f"{nome}.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


commit = _carregar("check_commit_msg")
release = _carregar("release")


@pytest.mark.parametrize(
    "cabecalho",
    [
        "🐛 fix(fila): parar o ffmpeg ao cancelar",  # o commit na branch da nuvem
        "🐛 fix(fila): parar o ffmpeg ao cancelar (#560)",  # o assunto depois do squash
    ],
)
def test_o_hook_aceita_o_commit_sem_numero_do_guia(cabecalho):
    erros, _avisos = commit.conferir(cabecalho)
    assert erros == []


def test_a_release_aceita_o_fragmento_com_o_numero_do_pr():
    secoes = release.secoes_dos_fragmentos(
        {"PR-560.fixed.md": "- Parar o ffmpeg ao cancelar (#560)."}
    )
    assert secoes == {"Fixed": "- Parar o ffmpeg ao cancelar (#560)."}


def test_a_release_recusa_o_fragmento_so_com_o_numero():
    """Controle: o prefixo `PR-` é o que faz o nome valer; `560.fixed.md` não passa."""
    with pytest.raises(release.ErroDeRelease):
        release.secoes_dos_fragmentos({"560.fixed.md": "- Algo (#560)."})


def test_as_novidades_mostram_o_fragmento_com_o_numero_do_pr():
    entradas = ler_fragmentos({"PR-560.fixed.md": "- Parar o ffmpeg ao cancelar (#560)."})
    assert [(e.categoria, e.texto) for e in entradas] == [
        ("fixed", "Parar o ffmpeg ao cancelar (#560).")
    ]
