"""GUIA_PY errado para a release cedo, dizendo o caminho que não existe."""

import importlib.util
from pathlib import Path

import pytest

_RAIZ = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("release_guia_py", _RAIZ / "bin" / "release.py")
release = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(release)


def test_guia_py_para_caminho_inexistente_diz_o_caminho(tmp_path, monkeypatch):
    caminho = tmp_path / "plugin-0.1" / "guia.py"
    monkeypatch.setenv("GUIA_PY", str(caminho))

    with pytest.raises(release.ErroDeRelease) as erro:
        release.motor_do_guia()

    assert f"GUIA_PY aponta para um arquivo que não existe: {caminho}" in str(erro.value)


def test_guia_py_valido_e_devolvido(tmp_path, monkeypatch):
    motor = tmp_path / "guia.py"
    motor.write_text("", encoding="utf-8")
    monkeypatch.setenv("GUIA_PY", str(motor))

    assert release.motor_do_guia() == str(motor)


@pytest.mark.parametrize("verificar", [True, False])
def test_guia_py_errado_para_a_release_antes_do_portao(tmp_path, monkeypatch, verificar):
    (tmp_path / "VERSION").write_text("0.8.0\n", encoding="utf-8")
    (tmp_path / "CHANGELOG.md").write_text("## [Unreleased]\n", encoding="utf-8")
    monkeypatch.setattr(release, "RAIZ", tmp_path)
    monkeypatch.setattr(release, "conferir_arvore", lambda versao: None)
    monkeypatch.setattr(release, "ler_fragmentos", lambda: {"D-1.fixed.md": "- conserto\n"})
    monkeypatch.setattr(release, "rodar_portao", lambda: pytest.fail("rodou o portão"))
    monkeypatch.setenv("GUIA_PY", str(tmp_path / "nao-existe.py"))

    with pytest.raises(release.ErroDeRelease, match="nao-existe.py"):
        release.preparar("0.8.1", "resumo", verificar=verificar)


# ---- a sugestão, quando a versão apontada foi trocada por outra --------------


def _instalar(plugin: Path, *versoes: str) -> None:
    for versao in versoes:
        motor = plugin / versao / "bin" / "guia.py"
        motor.parent.mkdir(parents=True)
        motor.write_text("", encoding="utf-8")


def _erro_do_motor(monkeypatch, caminho: Path) -> str:
    monkeypatch.setenv("GUIA_PY", str(caminho))
    with pytest.raises(release.ErroDeRelease) as erro:
        release.motor_do_guia()
    return str(erro.value)


def test_guia_py_de_versao_removida_sugere_a_mais_nova_comparada_como_versao(tmp_path, monkeypatch):
    _instalar(tmp_path, "0.9.3", "0.10.0", "0.8.1")
    (tmp_path / "0.11.0").mkdir()  # pasta sem o guia.py não é candidata

    erro = _erro_do_motor(monkeypatch, tmp_path / "0.7.0" / "bin" / "guia.py")

    listados = [linha.strip() for linha in erro.splitlines() if linha.startswith("  ")]
    assert listados == [
        str(tmp_path / versao / "bin" / "guia.py") for versao in ("0.10.0", "0.9.3", "0.8.1")
    ]
    assert f"defina GUIA_PY com o da versão mais nova: {listados[0]}" in erro


@pytest.mark.parametrize("pasta", ["0.7.0", "sem-versao"])
def test_guia_py_sem_versoes_irmas_diz_so_como_definir(tmp_path, monkeypatch, pasta):
    (tmp_path / "outra-coisa").mkdir()

    erro = _erro_do_motor(monkeypatch, tmp_path / pasta / "bin" / "guia.py")

    assert "defina GUIA_PY com o caminho do guia.py" in erro
    assert "mais nova" not in erro
