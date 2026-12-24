"""O preparo da release recusa cedo o que estragaria o CHANGELOG.

Na 0.8.0, cinco fragmentos de `changelog.d/` não começavam por `- ` e, depois de
compilados, viraram continuação da entrada anterior: o que separa uma entrada da
outra é só o marcador na margem.
"""

import importlib.util
from pathlib import Path

import pytest

_RAIZ = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("release_marcador", _RAIZ / "bin" / "release.py")
release = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(release)


@pytest.mark.parametrize(
    "texto",
    [
        "O backend serve a miniatura da capa.\n",
        "**The Review screens now follow the theme.** More text.\n",
        "-sem espaço\n",
        "* outro marcador\n",
        "  - recuado: continuaria a entrada anterior\n",
        "\nTexto depois de linha em branco\n- item\n",
    ],
)
def test_fragmento_sem_marcador_e_recusado_dizendo_o_arquivo_e_a_correcao(texto):
    with pytest.raises(release.ErroDeRelease) as erro:
        release.secoes_dos_fragmentos({"D-1.added.md": "- certo\n", "D-2.fixed.md": texto})

    assert "changelog.d/D-2.fixed.md" in str(erro.value)
    assert "D-1.added.md" not in str(erro.value)
    assert 'comece o texto por "- "' in str(erro.value)


def test_a_recusa_lista_todos_os_fragmentos_errados_de_uma_vez():
    with pytest.raises(release.ErroDeRelease) as erro:
        release.secoes_dos_fragmentos({"D-1.added.md": "um", "D-2.fixed.md": "dois"})

    assert "changelog.d/D-1.added.md" in str(erro.value)
    assert "changelog.d/D-2.fixed.md" in str(erro.value)


def test_fragmento_com_varios_itens_e_continuacao_recuada_passa():
    texto = "\n- **Um.** Começa aqui\n  e continua recuado.\n- Dois.\n"

    assert release.secoes_dos_fragmentos({"D-1.fixed.md": texto}) == {"Fixed": texto.strip()}


def test_os_fragmentos_do_repositorio_estao_prontos_para_a_release():
    """O erro aparece no PR que cria o fragmento, e não semanas depois."""
    release.secoes_dos_fragmentos(release.ler_fragmentos())
