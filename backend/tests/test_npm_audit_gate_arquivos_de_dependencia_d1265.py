"""Quais arquivos contam como "mexeu nas dependências", com git de verdade (D-1265).

A auditoria do PR #511 tirou `package-lock.json` da lista e os testes seguiram
verdes. Um PR só de lock (npm update, Dependabot) passaria com alerta alto
valendo como aviso. Aqui os nomes estão escritos à mão, não lidos da constante.
"""

import importlib.util
import json
import subprocess
from datetime import date
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parents[2] / "bin" / "npm_audit_gate.py"
_spec = importlib.util.spec_from_file_location("npm_audit_gate_arquivos_d1265", _SCRIPT)
portao = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(portao)


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.email=t@t", "-c", "user.name=t", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    ).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    """Duas pastas de pacote com tudo commitado; devolve o repo e o commit base."""
    for pasta in ("frontend", "video-renderer"):
        (tmp_path / pasta / "src").mkdir(parents=True)
        for nome in ("package.json", "package-lock.json", "npm-shrinkwrap.json", "src/app.ts"):
            (tmp_path / pasta / nome).write_text("{}\n", encoding="utf-8")
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "base")
    return tmp_path, _git(tmp_path, "rev-parse", "HEAD")


@pytest.mark.parametrize("arquivo", ["package.json", "package-lock.json", "npm-shrinkwrap.json"])
@pytest.mark.parametrize("commitado", [True, False])
def test_mudar_arquivo_de_dependencia_da_pasta_barra(repo, monkeypatch, arquivo, commitado):
    raiz, base = repo
    (raiz / "frontend" / arquivo).write_text('{"mudou": 1}\n', encoding="utf-8")
    if commitado:
        _git(raiz, "commit", "-qam", "muda")
    monkeypatch.chdir(raiz / "frontend")

    assert portao.decidir_pelo_diff(base, portao.rodar_git).barra


@pytest.mark.parametrize("arquivo", ["frontend/src/app.ts", "video-renderer/package-lock.json"])
def test_codigo_ou_lock_de_outra_pasta_nao_barra(repo, monkeypatch, arquivo):
    raiz, base = repo
    (raiz / arquivo).write_text('{"mudou": 1}\n', encoding="utf-8")
    _git(raiz, "commit", "-qam", "muda")
    monkeypatch.chdir(raiz / "frontend")

    assert not portao.decidir_pelo_diff(base, portao.rodar_git).barra


def test_sem_alerta_grava_lista_vazia_para_o_job_agendado(monkeypatch, tmp_path):
    """O job diário lê o JSON para fechar issue; sem ele o passo falha todo dia."""
    destino = tmp_path / "barram.json"
    monkeypatch.setattr(portao, "rodar_npm_audit", lambda: {"vulnerabilities": {}})

    assert portao.main(date(2026, 12, 1), json_barram=str(destino)) == 0
    assert json.loads(destino.read_text(encoding="utf-8")) == []
