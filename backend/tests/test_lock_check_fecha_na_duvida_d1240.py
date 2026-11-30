"""O Lock Check reprova quando não consegue julgar (D-1240) e as sobras da D-1229.

D-1240: com o SHA do base vazio, `git cat-file blob ":caminho"` lia o índice do
checkout, e o juiz virava o do PR; uma linha do `--name-status` sem TAB virava
`add`, que é livre.

D-1229: nenhum teste via o `core.quotePath` do workflow; o `cat` das mensagens
imprimia comando do runner; o hook liberava o commit quando o git falhava.

Roda os próprios passos do `lock-check.yml` no bash, sobre um repositório
temporário.
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests.test_lock_check_merge_base_d1220 import (
    ANTIGO,
    CHECK_LOCK,
    CODIGO,
    MARCA,
    RAIZ,
    Repo,
)
from tests.test_lock_check_nome_e_link_d1222 import (
    ACENTUADO,
    ARQUIVO,
    COM_SEPARADOR_UNICODE,
    _commitar_o_indice,
    _no_indice,
)
from tests.test_lock_check_regras_do_base_d1227 import (
    JUIZ,
    _ignorar_os_testes,
    _job,
    _mudar_o_teste,
    _rodar,
)


@pytest.fixture
def repo(tmp_path, monkeypatch) -> Repo:
    """`main` com o juiz versionado, um teste e um módulo; a branch é `pr`."""
    monkeypatch.setenv("PYTHONIOENCODING", "utf-8")
    repo = Repo(tmp_path)
    for caminho in JUIZ:
        repo.escrever(caminho, (RAIZ / caminho).read_text(encoding="utf-8"))
    repo.escrever(ANTIGO, "def test_antigo():\n    assert 1 + 1 == 2\n")
    repo.escrever(CODIGO, "VALOR = 1\n")
    repo.commit("base")
    repo.git("checkout", "--quiet", "-b", "pr")
    runner = tmp_path / "runner"
    runner.mkdir()
    # No bash do passo, `python` é o interpretador dos testes, que tem o PyYAML.
    repo.ambiente |= {
        "RUNNER_TEMP": runner.as_posix(),
        "PATH": os.pathsep.join([str(Path(sys.executable).parent), os.environ["PATH"]]),
        "PYTHONIOENCODING": "utf-8",
    }
    return repo


# ----- D-1240: sem o SHA do base não há juiz --------------------------------


@pytest.mark.integration
def test_pr_com_o_sha_do_base_vazio_nao_usa_o_juiz_do_proprio_pr(repo):
    """Com o base vazio, `:caminho` é o índice do checkout: a regra do PR."""
    _ignorar_os_testes(repo)
    _mudar_o_teste(repo)
    head = repo.commit("afrouxa o check e muda o teste")

    codigo, saida = _job(repo, "pull_request", "", head)

    assert codigo != 0, saida
    assert "SHA do base" in saida


@pytest.mark.integration
def test_pr_com_o_sha_do_base_vazio_reprova_mesmo_sem_mexer_em_teste(repo):
    repo.escrever(CODIGO, "VALOR = 2\n")
    head = repo.commit("muda o codigo")

    codigo, saida = _job(repo, "pull_request", "", head)

    assert codigo != 0, saida


# ----- D-1240: linha que o check não lê -------------------------------------

LINHAS_ILEGIVEIS = {
    "sem-tab": "backend/tests/test_migrations.py",
    "espaco-no-lugar-do-tab": "M backend/tests/test_migrations.py",
    "status-desconhecido": "U\tbackend/tests/test_migrations.py",
    "rename-sem-o-destino": "R100\tbackend/tests/test_migrations.py",
    "status-sem-caminho": "M",
}


@pytest.fixture
def juiz_fora_do_checkout(tmp_path, monkeypatch):
    """No CI a raiz do juiz é uma pasta sem o código: lá nada "existe"."""
    spec = importlib.util.spec_from_file_location("check_lock_d1240", CHECK_LOCK)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    monkeypatch.setattr(modulo, "REPO_ROOT", tmp_path)
    return modulo


def _ci(modulo, pasta: Path, linhas: str, mensagem: str) -> int:
    alterados, mensagens = pasta / "alterados", pasta / "mensagens"
    alterados.write_text(linhas + "\n", encoding="utf-8")
    mensagens.write_text(mensagem, encoding="utf-8")
    return modulo.main(["ci", "--files", str(alterados), "--messages", str(mensagens)])


@pytest.mark.parametrize("mensagem", ["sem marca", MARCA], ids=["sem-marca", "com-marca"])
@pytest.mark.parametrize("caso", LINHAS_ILEGIVEIS)
def test_linha_que_o_check_nao_le_reprova(juiz_fora_do_checkout, tmp_path, capsys, caso, mensagem):
    """Sem saber o que mudou não há o que liberar, nem com marca."""
    codigo = _ci(juiz_fora_do_checkout, tmp_path, LINHAS_ILEGIVEIS[caso], mensagem)

    saida = capsys.readouterr()
    assert codigo == 1, saida.out
    assert "nao le" in saida.err
    assert "OK" not in saida.out


def test_linha_bem_formada_de_arquivo_novo_segue_livre(juiz_fora_do_checkout, tmp_path, capsys):
    codigo = _ci(juiz_fora_do_checkout, tmp_path, "A\tbackend/tests/test_novo.py", "novo")

    assert codigo == 0, capsys.readouterr().err


# ----- D-1229: o hook não libera quando o git falha -------------------------


def _hook_sem_git_util(pasta: Path, ambiente: dict[str, str]) -> subprocess.CompletedProcess[str]:
    mensagem = pasta / "mensagem"
    mensagem.write_text("qualquer coisa", encoding="utf-8")
    return subprocess.run(
        [sys.executable, str(CHECK_LOCK), "hook", str(mensagem)],
        cwd=pasta,
        env=ambiente,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )


@pytest.mark.integration
def test_hook_bloqueia_quando_o_git_recusa_o_comando(tmp_path):
    """Fora de um repositório o `git diff --cached` sai com erro."""
    ambiente = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    ambiente |= {"GIT_CEILING_DIRECTORIES": str(tmp_path.parent), "PYTHONIOENCODING": "utf-8"}

    resultado = _hook_sem_git_util(tmp_path, ambiente)

    assert resultado.returncode == 1, resultado.stderr
    assert "COMMIT BLOQUEADO" in resultado.stderr


def test_hook_bloqueia_quando_o_git_nao_existe(tmp_path):
    ambiente = os.environ | {"PATH": str(tmp_path), "PYTHONIOENCODING": "utf-8"}

    resultado = _hook_sem_git_util(tmp_path, ambiente)

    assert resultado.returncode == 1, resultado.stderr
    assert "COMMIT BLOQUEADO" in resultado.stderr


# ----- D-1229: o quotePath é do workflow, não da máquina --------------------

SEM_QUOTE_PATH = {
    "GIT_CONFIG_COUNT": "1",
    "GIT_CONFIG_KEY_0": "core.quotePath",
    "GIT_CONFIG_VALUE_0": "false",
}


@pytest.mark.integration
@pytest.mark.parametrize("evento", ["pull_request", "push"])
@pytest.mark.parametrize("nome", [ACENTUADO, COM_SEPARADOR_UNICODE], ids=["acento", "u2028"])
def test_coleta_cita_o_nome_mesmo_com_o_quote_path_desligado(repo, evento, nome):
    _no_indice(repo, ARQUIVO, nome, "original\n")
    base = _commitar_o_indice(repo, "teste novo")
    _no_indice(repo, ARQUIVO, nome, "outro\n")
    head = _commitar_o_indice(repo, "mexe no teste")
    repo.ambiente |= SEM_QUOTE_PATH
    # Controle: sem o `-c` do workflow, este ambiente entrega o nome cru.
    assert not repo.git("diff", "--name-status", base, head).isascii()

    coletados, codigo, erro = repo.lock_check(evento, base, head)

    assert len(coletados) == 1, coletados
    assert coletados[0].isascii(), coletados
    assert codigo == 1, erro
    assert "operacao: modify" in erro


# ----- D-1229: texto do PR no log não vira comando do runner ----------------

PARAR = "::stop-commands::"
MENSAGEM_QUE_FORJA = (
    "mexe no teste\n\n::error::forjado\n  ::add-mask::forjado\nantes ##[error]forjado"
)
# Passa no `*.test.ts` travado; o formato antigo `##[` vale no meio da linha.
NOME_QUE_FORJA = "frontend/src/a##[error]forjado.test.ts"


def _o_que_o_runner_executaria(saida: str) -> tuple[list[str], list[str], str | None]:
    """(comandos executados, senhas usadas, senha ainda sem retomada)."""
    executados: list[str] = []
    senhas: list[str] = []
    parado: str | None = None
    for linha in saida.splitlines():
        if parado is not None:
            if linha.strip() == f"::{parado}::":
                parado = None
        elif linha.lstrip().startswith(PARAR):
            parado = linha.lstrip().removeprefix(PARAR)
            senhas.append(parado)
        elif linha.lstrip().startswith("::") or "##[" in linha:
            executados.append(linha)
    return executados, senhas, parado


def _coletar(repo: Repo, base: str, head: str) -> str:
    codigo, saida = _rodar(
        repo,
        "Collect changed files and commit messages",
        {
            "github.event_name": "pull_request",
            "steps.range.outputs.base": base,
            "steps.range.outputs.head": head,
        },
    )
    assert codigo == 0, saida
    return saida


def test_o_simulador_enxerga_comando_forjado():
    """Controle: sem isto, um simulador cego deixaria os dois testes verdes."""
    executados, _, _ = _o_que_o_runner_executaria("ok\n  ::error::x\na ##[error]y")

    assert executados == ["  ::error::x", "a ##[error]y"]


@pytest.mark.integration
def test_mensagem_e_nome_no_log_da_coleta_nao_viram_comando(repo):
    base = repo.git("rev-parse", "HEAD")
    _no_indice(repo, ARQUIVO, NOME_QUE_FORJA, "novo\n")
    head = _commitar_o_indice(repo, MENSAGEM_QUE_FORJA)

    saida = _coletar(repo, base, head)
    executados, senhas, sem_retomada = _o_que_o_runner_executaria(saida)

    assert executados == []
    assert sem_retomada is None
    # O log continua mostrando o que serve para depurar.
    assert "::error::forjado" in saida
    assert NOME_QUE_FORJA in saida
    assert len(senhas) == 1


@pytest.mark.integration
def test_a_senha_do_stop_commands_muda_a_cada_execucao(repo):
    """Senha fixa o PR escreveria na própria mensagem para religar os comandos."""
    base = repo.git("rev-parse", "HEAD")
    repo.escrever(CODIGO, "VALOR = 2\n")
    head = repo.commit("muda o codigo")

    senhas = [_o_que_o_runner_executaria(_coletar(repo, base, head))[1][0] for _ in range(2)]

    assert senhas[0] != senhas[1]
    assert min(len(senha) for senha in senhas) >= 32


@pytest.mark.integration
def test_nome_do_pr_na_recusa_do_check_nao_vira_comando(repo):
    _no_indice(repo, ARQUIVO, NOME_QUE_FORJA, "original\n")
    base = _commitar_o_indice(repo, "teste novo")
    _no_indice(repo, ARQUIVO, NOME_QUE_FORJA, "outro\n")
    head = _commitar_o_indice(repo, "mexe no teste")

    codigo, saida = _job(repo, "pull_request", base, head)
    executados, _, sem_retomada = _o_que_o_runner_executaria(saida)

    assert codigo == 1, saida
    assert NOME_QUE_FORJA in saida
    assert executados == []
    # Reprovado também retoma: o job não termina com os comandos desligados.
    assert sem_retomada is None
