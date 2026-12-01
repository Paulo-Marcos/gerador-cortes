"""Alerta alto do npm audit só barra quem mexeu nas dependências da pasta (D-1265).

Em 01/12 a fila congelou duas vezes: um aviso novo em biblioteca que nenhum PR
tocou (react-router e cross-spawn, depois ws) deixou vermelho todo PR. Sem mudar
o `package.json` nem o lock, o PR não trouxe o alerta nem consegue tirá-lo.
"""

import importlib.util
import json
from datetime import date
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parents[2] / "bin" / "npm_audit_gate.py"
_spec = importlib.util.spec_from_file_location("npm_audit_gate_d1265", _SCRIPT)
portao = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(portao)

HOJE = date(2026, 12, 1)
TOCOU = portao.Decisao(True, "a mudança mexe em frontend/package-lock.json")
INTACTO = portao.Decisao(False, "a mudança não mexe em package.json nem package-lock.json")
BASE = "b" * 40
CABECA = "c" * 40
MERGE_DO_PR = f"tree t\nparent {BASE}\nparent {CABECA}\nauthor a\n\nparent no corpo não conta\n"


def _relatorio(ghsa, severidade):
    aviso = {
        "name": "ws",
        "severity": severidade,
        "title": "falha no ws",
        "url": f"https://github.com/advisories/{ghsa}",
    }
    return {"vulnerabilities": {"ws": {"via": [aviso]}}}


def _rodar(monkeypatch, relatorio, decisao, **kwargs):
    monkeypatch.setattr(portao, "rodar_npm_audit", lambda: relatorio)
    return portao.main(HOJE, decidir_agora=lambda: decisao, **kwargs)


# ----- a tabela de decisão -------------------------------------------------


def test_tocou_com_alerta_alto_reprova(monkeypatch):
    assert _rodar(monkeypatch, _relatorio("GHSA-novo", "high"), TOCOU) == 1


def test_intacto_com_alerta_alto_avisa_com_o_ghsa_e_passa(monkeypatch, capsys):
    codigo = _rodar(monkeypatch, _relatorio("GHSA-novo", "critical"), INTACTO)

    saida = capsys.readouterr().out
    assert codigo == 0
    assert "::warning title=npm audit GHSA-novo::" in saida
    assert "AVISO" in saida


def test_tocou_com_alerta_moderado_passa(monkeypatch):
    assert _rodar(monkeypatch, _relatorio("GHSA-novo", "moderate"), TOCOU) == 0


def test_tocou_com_excecao_vigente_passa(monkeypatch):
    aceito = next(iter(portao.EXCECOES))

    assert _rodar(monkeypatch, _relatorio(aceito, "high"), TOCOU) == 0


def test_sem_alerta_alto_nem_pergunta_o_diff(monkeypatch):
    def nao_chame():
        raise AssertionError("o diff só se mede com alerta alto")

    monkeypatch.setattr(portao, "rodar_npm_audit", lambda: _relatorio("GHSA-x", "low"))
    assert portao.main(HOJE, decidir_agora=nao_chame) == 0


def test_sem_decisao_informada_o_portao_e_estrito(monkeypatch):
    monkeypatch.setattr(portao, "rodar_npm_audit", lambda: _relatorio("GHSA-novo", "high"))

    assert portao.main(HOJE) == 1


def test_grava_os_alertas_que_barrariam_para_o_job_agendado(monkeypatch, tmp_path):
    destino = tmp_path / "barram.json"

    _rodar(monkeypatch, _relatorio("GHSA-novo", "high"), INTACTO, json_barram=str(destino))

    gravado = json.loads(destino.read_text(encoding="utf-8"))
    assert [(a["ghsa"], a["pacote"], a["severidade"]) for a in gravado] == [
        ("GHSA-novo", "ws", "high")
    ]


# ----- de onde vem o diff ---------------------------------------------------


def _git(respostas):
    """Git de mentira: cada chamada devolve a resposta do primeiro prefixo que casa."""
    chamadas = []

    def git(*args):
        chamadas.append(args)
        for prefixo, resposta in respostas.items():
            if args[: len(prefixo)] == prefixo:
                if isinstance(resposta, Exception):
                    raise resposta
                return resposta
        raise AssertionError(f"git inesperado: {args}")

    git.chamadas = chamadas
    return git


def test_pr_no_github_compara_o_merge_com_o_primeiro_pai(monkeypatch):
    git = _git(
        {
            ("cat-file",): MERGE_DO_PR,
            ("fetch",): "",
            ("diff",): "frontend/package-lock.json\n",
        }
    )

    decisao = portao.decidir(None, {"GITHUB_EVENT_NAME": "pull_request"}, git)

    assert decisao.barra
    assert ("fetch", "--no-tags", "--depth=1", "origin", BASE) in git.chamadas
    assert git.chamadas[-1] == ("diff", "--name-only", BASE, "--", *portao.ARQUIVOS_DE_DEPENDENCIA)


def test_pr_que_nao_mexe_no_lock_nao_barra():
    git = _git({("cat-file",): MERGE_DO_PR, ("fetch",): "", ("diff",): ""})

    assert not portao.decidir(None, {"GITHUB_EVENT_NAME": "pull_request"}, git).barra


def test_push_na_main_avisa_sem_perguntar_ao_git():
    git = _git({})

    assert not portao.decidir(None, {"GITHUB_EVENT_NAME": "push"}, git).barra
    assert git.chamadas == []


@pytest.mark.parametrize("evento", ["schedule", "workflow_dispatch"])
def test_rodada_agendada_ou_manual_e_estrita(evento):
    assert portao.decidir(None, {"GITHUB_EVENT_NAME": evento}, _git({})).barra


def test_base_explicita_mede_desde_o_merge_base(monkeypatch):
    git = _git({("merge-base",): f"{BASE}\n", ("diff",): ""})

    decisao = portao.decidir(None, {"NPM_AUDIT_BASE": "origin/main"}, git)

    assert not decisao.barra
    assert git.chamadas[0] == ("merge-base", "origin/main", "HEAD")


def test_fora_do_ci_mede_contra_a_origin_main():
    git = _git({("merge-base",): f"{BASE}\n", ("diff",): "package.json\n"})

    assert portao.decidir(None, {}, git).barra
    assert git.chamadas[0] == ("merge-base", "origin/main", "HEAD")


def test_diff_que_nao_se_descobre_deixa_estrito():
    git = _git({("cat-file",): MERGE_DO_PR, ("fetch",): RuntimeError("sem rede")})

    decisao = portao.decidir(None, {"GITHUB_EVENT_NAME": "pull_request"}, git)

    assert decisao.barra
    assert "sem rede" in decisao.motivo


def test_checkout_que_nao_e_merge_deixa_estrito():
    um_pai = f"tree t\nparent {BASE}\n\nmensagem\n"

    assert portao.decidir(
        None, {"GITHUB_EVENT_NAME": "pull_request"}, _git({("cat-file",): um_pai})
    ).barra


def test_git_de_verdade_falha_com_runtime_error(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    with pytest.raises(RuntimeError):
        portao.rodar_git("rev-parse", "--verify", "ref-que-nao-existe")
