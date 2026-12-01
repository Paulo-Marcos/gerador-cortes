"""O job agendado abre uma issue por GHSA novo e fecha a do que sumiu (D-1265)."""

import importlib.util
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parents[2] / "bin" / "npm_audit_issues.py"
_spec = importlib.util.spec_from_file_location("npm_audit_issues", _SCRIPT)
issues = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(issues)

EXECUCAO = "https://github.com/dono/repo/actions/runs/1"
WS = {"ghsa": "GHSA-ws", "pacote": "ws", "severidade": "high", "titulo": "DoS no ws"}
ROUTER = {"ghsa": "GHSA-rr", "pacote": "react-router", "severidade": "critical", "titulo": "XSS"}


def test_ghsa_novo_abre_uma_issue_com_as_pastas_onde_aparece():
    abrir, fechar = issues.planejar({"frontend": [WS], "video-renderer": [WS]}, [], EXECUCAO)

    assert fechar == []
    assert [t for t, _ in abrir] == ["npm audit: GHSA-ws (ws, high)"]
    assert "`frontend/`, `video-renderer/`" in abrir[0][1]
    assert "https://github.com/advisories/GHSA-ws" in abrir[0][1]


def test_ghsa_com_issue_aberta_nao_duplica():
    abertas = [{"number": 7, "title": "npm audit: GHSA-ws (ws, high)"}]

    abrir, fechar = issues.planejar({"frontend": [WS, ROUTER]}, abertas, EXECUCAO)

    assert [t for t, _ in abrir] == ["npm audit: GHSA-rr (react-router, critical)"]
    assert fechar == []


def test_ghsa_que_sumiu_do_relatorio_fecha_a_issue():
    abertas = [
        {"number": 7, "title": "npm audit: GHSA-ws (ws, high)"},
        {"number": 9, "title": "outra issue que cita npm audit: no meio"},
    ]

    abrir, fechar = issues.planejar({"frontend": [], "video-renderer": []}, abertas, EXECUCAO)

    assert abrir == []
    assert fechar == [7]


def test_titulo_e_ghsa_fazem_ida_e_volta():
    assert issues.ghsa_do_titulo(issues.titulo(WS)) == "GHSA-ws"
    assert issues.ghsa_do_titulo("Outra coisa") is None
