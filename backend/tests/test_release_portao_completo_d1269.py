"""A release roda TUDO: o portão dela nunca é o enxuto (D-1269).

O portão do ship passou a rodar só os testes envolvidos, e o CI é o juiz do PR. O
combinado com o dono: "quando for subir uma release, aí sim a gente roda tudo".
Quem promete isso é o `rodar_portao` do `bin/release.py`, e estes testes o prendem:
a lista inteira de comandos, com o pytest em duas partes que somam a suíte (os
`integration` entram), o frontend e o renderer; nenhum caminho passa pelo
`bin/portao.py`; e nada da release é escrito antes de ele passar.
"""

import configparser
import importlib.util
from pathlib import Path

import pytest

_RAIZ = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("release_d1269", _RAIZ / "bin" / "release.py")
release = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(release)

PORTAO_DA_RELEASE = [
    ("backend", "python -m ruff check ."),
    ("backend", "python -m ruff format --check ."),
    (
        "backend",
        "python -c from importlinter.cli import lint_imports_command; lint_imports_command()",
    ),
    ("backend", "python -m pytest -q -p no:randomly -m not integration -n 6"),
    ("backend", "python -m pytest -q -p no:randomly -m integration -n 4"),
    ("frontend", "npm run lint"),
    ("frontend", "npx tsc --noEmit"),
    ("frontend", "npx vitest run"),
    ("frontend", "npm run build"),
    ("video-renderer", "npm run lint"),
    ("video-renderer", "npm run test:cards"),
    ("video-renderer", "npm run build"),
]


@pytest.fixture
def comandos(monkeypatch) -> list[tuple[str, str]]:
    """Os comandos que a release mandaria rodar, sem rodar nenhum."""
    rodados: list[tuple[str, str]] = []

    def anotar(comando, pasta=None, env=None, timeout=1800):
        pasta = (pasta or release.RAIZ).name
        if "pytest" in comando:
            assert (env or {}).get("PYTEST_ADDOPTS") == "", "o ambiente filtraria a suíte"
        rodados.append((pasta, " ".join([Path(comando[0]).stem, *comando[1:]])))
        return ""

    monkeypatch.setattr(release, "rodar", anotar)
    monkeypatch.setattr(release, "executavel", lambda nome: f"C:/node/{nome}.cmd")
    monkeypatch.setattr(release.sys, "executable", "C:/venv/python.exe")
    return rodados


@pytest.mark.parametrize("modo", ["", "delta", "full"])
def test_a_release_roda_o_portao_inteiro_em_qualquer_modo_do_guia(comandos, monkeypatch, modo):
    monkeypatch.setenv("GUIA_GATE_MODE", modo)

    release.rodar_portao()

    assert comandos == PORTAO_DA_RELEASE


def test_o_pytest_da_release_nao_perde_os_integration_por_configuracao():
    """Em duas partes que somam a suíte, só o `addopts` poderia filtrá-la em silêncio."""
    config = configparser.ConfigParser()
    config.read(_RAIZ / "backend" / "pytest.ini", encoding="utf-8")

    opcoes = config["pytest"]["addopts"].split()

    assert not [o for o in opcoes if o.startswith(("-m", "-k", "--ignore", "--deselect"))]


def test_portao_reprovado_para_a_release_antes_de_escrever(comandos, monkeypatch):
    escritos = []
    for nome in ("conferir_arvore", "conferir_versao_pedida"):
        monkeypatch.setattr(release, nome, lambda *a: None)
    monkeypatch.setattr(release, "ler_fragmentos", dict)
    monkeypatch.setattr(release, "nivel_sugerido", lambda *a: "minor")
    for nome in ("atualizar_copias", "compilar_fragmentos", "gravar_changelog", "commitar"):
        monkeypatch.setattr(release, nome, lambda *a, nome=nome: escritos.append(nome))

    def reprova():
        raise release.ErroDeRelease("falhou: npx vitest run")

    monkeypatch.setattr(release, "rodar_portao", reprova)

    with pytest.raises(release.ErroDeRelease, match="vitest"):
        release.preparar("9.9.9", "resumo", verificar=False)

    assert escritos == []


@pytest.mark.parametrize("modo", ["", "delta", "full"])
def test_release_verde_roda_o_portao_antes_de_escrever(comandos, monkeypatch, modo):
    monkeypatch.setenv("GUIA_GATE_MODE", modo)
    ordem = []
    for nome in ("conferir_arvore", "conferir_versao_pedida", "imprimir_como_abrir_o_pr"):
        monkeypatch.setattr(release, nome, lambda *a: None)
    monkeypatch.setattr(release, "ler_fragmentos", dict)
    monkeypatch.setattr(release, "nivel_sugerido", lambda *a: "minor")
    for nome in ("rodar_portao", "atualizar_copias", "gravar_changelog", "commitar"):
        monkeypatch.setattr(release, nome, lambda *a, nome=nome: ordem.append(nome))

    release.preparar("9.9.9", "resumo", verificar=False)

    assert ordem == ["rodar_portao", "atualizar_copias", "gravar_changelog", "commitar"]
