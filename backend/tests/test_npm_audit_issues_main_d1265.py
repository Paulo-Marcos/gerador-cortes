"""O `main` do alarme conversa com o gh: só lê as issues do job, abre e fecha (D-1265)."""

import importlib.util
import json
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parents[2] / "bin" / "npm_audit_issues.py"
_spec = importlib.util.spec_from_file_location("npm_audit_issues_main", _SCRIPT)
issues = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(issues)

WS = {"ghsa": "GHSA-ws", "pacote": "ws", "severidade": "high", "titulo": "DoS no ws"}


def test_main_le_so_as_issues_do_job_abre_o_novo_e_fecha_o_que_sumiu(monkeypatch, tmp_path):
    barram = tmp_path / "frontend.json"
    barram.write_text(json.dumps([WS]), encoding="utf-8")
    chamadas = []

    def gh(*args):
        chamadas.append(args)
        if args[:2] == ("issue", "list"):
            return json.dumps([{"number": 3, "title": "npm audit: GHSA-velho (x, high)"}])
        return "https://github.com/dono/repo/issues/4\n"

    monkeypatch.setattr(issues, "gh", gh)

    assert issues.main([f"frontend={barram}"]) == 0

    listar, criar, fechar = chamadas
    assert listar[listar.index("--author") + 1] == "app/github-actions"
    assert criar[:4] == ("issue", "create", "--title", "npm audit: GHSA-ws (ws, high)")
    assert fechar[:3] == ("issue", "close", "3")
