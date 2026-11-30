"""O Lock Check julga o que o PR mexeu, não o que a `main` ganhou depois (D-1220).

No `pull_request`, `base.sha` é a ponta da `main`. Comparada direto com o head,
todo teste que entrou na `main` depois que a branch nasceu aparecia como apagado,
e o check reprovava um PR que não tocava em teste nenhum (2 vezes no PR #464).

Aqui rodam os próprios passos do `lock-check.yml`, no bash, sobre um repositório
temporário; depois o `check-lock.py ci` com o registro de travas versionado.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

pytestmark = pytest.mark.integration

RAIZ = Path(__file__).resolve().parents[2]
WORKFLOW = RAIZ / ".github" / "workflows" / "lock-check.yml"
CHECK_LOCK = RAIZ / "bin" / "check-lock.py"
EXPRESSAO = re.compile(r"\$\{\{\s*(.+?)\s*\}\}")

ANTIGO = "backend/tests/test_antigo.py"
DA_MAIN = "backend/tests/test_que_entrou_na_main.py"
CODIGO = "backend/app/codigo.py"
MARCA = "[unlock:testes-sao-contrato] motivo: autorizado pelo dono"
SHA_ZERADO = "0" * 40
SHA_INEXISTENTE = "deadbeef" * 5


def _passos() -> dict[str, dict]:
    job = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["check-locks"]
    return {passo["name"]: passo for passo in job["steps"]}


def _bash() -> str:
    if sys.platform != "win32":
        return "bash"
    # No Windows o `bash` do PATH pode ser o do WSL; o certo vem junto do git.
    exec_path = subprocess.run(
        ["git", "--exec-path"], capture_output=True, text=True, check=True, timeout=60
    ).stdout.strip()
    return str(Path(exec_path).parents[2] / "bin" / "bash.exe")


class Repo:
    """Repositório de mentira, isolado da configuração de git da máquina."""

    def __init__(self, pasta: Path) -> None:
        self.pasta = pasta / "repo"
        self.pasta.mkdir()
        self.fora = pasta
        config = pasta / "gitconfig"
        config.write_text(
            "[user]\n\tname = Teste\n\temail = teste@exemplo.invalid\n", encoding="utf-8"
        )
        self.ambiente = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.ambiente |= {"GIT_CONFIG_GLOBAL": str(config), "GIT_CONFIG_NOSYSTEM": "1"}
        self.git("init", "--quiet", "--initial-branch=main")

    def git(self, *argumentos: str) -> str:
        return subprocess.run(
            ["git", *argumentos],
            cwd=self.pasta,
            env=self.ambiente,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
            timeout=60,
        ).stdout.strip()

    def escrever(self, caminho: str, texto: str) -> None:
        arquivo = self.pasta / caminho
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(texto, encoding="utf-8")

    def commit(self, mensagem: str) -> str:
        self.git("add", "--all")
        self.git("commit", "--quiet", "-m", mensagem)
        return self.git("rev-parse", "HEAD")

    def rodar_passo(self, nome: str, contexto: dict[str, str]) -> None:
        # Expressão que o contexto não conhece é KeyError: o workflow mudou.
        script = self.fora / "passo.sh"
        corpo = EXPRESSAO.sub(lambda achado: contexto[achado[1]], _passos()[nome]["run"])
        script.write_bytes(corpo.encode("utf-8"))
        # As mesmas opções do `shell: bash` do GitHub Actions.
        resultado = subprocess.run(
            [_bash(), "--noprofile", "--norc", "-eo", "pipefail", script.as_posix()],
            cwd=self.pasta,
            env=self.ambiente | {"GITHUB_OUTPUT": (self.fora / "saida").as_posix()},
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
        assert resultado.returncode == 0, resultado.stdout + resultado.stderr

    def lock_check(self, evento: str, base: str, head: str) -> tuple[list[str], int, str]:
        """(arquivos que o workflow coletou, código do check, saída de erro)."""
        (self.fora / "saida").write_text("", encoding="utf-8")
        eh_pr = evento == "pull_request"
        self.rodar_passo(
            "Determine commit range",
            {
                "github.event_name": evento,
                "github.event.pull_request.base.sha": base if eh_pr else "",
                "github.event.pull_request.head.sha": head if eh_pr else "",
                "github.event.before": "" if eh_pr else base,
                "github.sha": SHA_INEXISTENTE if eh_pr else head,
            },
        )
        linhas = (self.fora / "saida").read_text(encoding="utf-8").splitlines()
        intervalo = dict(linha.split("=", 1) for linha in linhas)
        self.rodar_passo(
            "Collect changed files and commit messages",
            {
                "github.event_name": evento,
                "steps.range.outputs.base": intervalo["base"],
                "steps.range.outputs.head": intervalo["head"],
            },
        )
        coletados = (self.pasta / ".changed-files").read_text(encoding="utf-8").splitlines()
        check = subprocess.run(
            [sys.executable, str(CHECK_LOCK), "ci"]
            + ["--files", ".changed-files", "--messages", ".commit-messages"],
            cwd=self.pasta,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
        return coletados, check.returncode, check.stderr


@pytest.fixture
def repo(tmp_path) -> Repo:
    """`main` com um teste e um módulo; a branch `pr` nasce daqui."""
    repo = Repo(tmp_path)
    repo.escrever(ANTIGO, "def test_antigo():\n    assert 1 + 1 == 2\n")
    repo.escrever(CODIGO, "VALOR = 1\n")
    repo.commit("base")
    repo.git("branch", "pr")
    return repo


def _main_anda(repo: Repo, mensagem: str = "teste novo na main") -> str:
    repo.git("checkout", "--quiet", "main")
    repo.escrever(DA_MAIN, "def test_da_main():\n    assert True\n")
    ponta = repo.commit(mensagem)
    repo.git("checkout", "--quiet", "pr")
    return ponta


def _mexer_no_teste_antigo(repo: Repo, operacao: str) -> None:
    if operacao == "modify":
        repo.escrever(ANTIGO, "def test_antigo():\n    assert True\n")
    elif operacao == "delete":
        repo.git("rm", "--quiet", ANTIGO)
    else:
        repo.git("mv", ANTIGO, "backend/tests/test_renomeado.py")


def test_main_andou_com_teste_novo_e_o_pr_nao_toca_nele_passa(repo):
    main = _main_anda(repo)
    repo.escrever(CODIGO, "VALOR = 2\n")
    head = repo.commit("muda o codigo")

    coletados, codigo, erro = repo.lock_check("pull_request", main, head)

    assert coletados == [f"M\t{CODIGO}"]
    assert codigo == 0, erro


@pytest.mark.parametrize("operacao", ["modify", "delete", "rename"])
def test_pr_que_mexe_em_teste_travado_sem_marca_reprova(repo, operacao):
    main = _main_anda(repo)
    _mexer_no_teste_antigo(repo, operacao)
    head = repo.commit("mexe no teste")

    _, codigo, erro = repo.lock_check("pull_request", main, head)

    assert codigo == 1
    assert ANTIGO in erro
    assert DA_MAIN not in erro


def test_marca_no_commit_do_pr_continua_liberando(repo):
    main = _main_anda(repo)
    _mexer_no_teste_antigo(repo, "modify")
    head = repo.commit(f"mexe no teste\n\n{MARCA}")

    _, codigo, erro = repo.lock_check("pull_request", main, head)

    assert codigo == 0, erro


def test_marca_escrita_so_na_main_nao_libera_o_pr(repo):
    """No `git log`, três pontos trariam os commits dos dois lados."""
    main = _main_anda(repo, f"teste novo na main\n\n{MARCA}")
    _mexer_no_teste_antigo(repo, "modify")
    head = repo.commit("mexe no teste")

    _, codigo, _erro = repo.lock_check("pull_request", main, head)

    assert codigo == 1


def test_pr_que_traz_a_main_e_apaga_o_teste_dela_reprova(repo):
    main = _main_anda(repo)
    repo.git("merge", "--quiet", "--no-ff", "-m", "Merge main", "main")
    repo.git("rm", "--quiet", DA_MAIN)
    head = repo.commit("apaga o teste que veio da main")

    _, codigo, erro = repo.lock_check("pull_request", main, head)

    assert codigo == 1
    assert DA_MAIN in erro


def test_push_que_apaga_teste_travado_reprova(repo):
    antes = repo.git("rev-parse", "main")
    repo.git("checkout", "--quiet", "main")
    _mexer_no_teste_antigo(repo, "delete")
    depois = repo.commit("apaga o teste")

    _, codigo, erro = repo.lock_check("push", antes, depois)

    assert codigo == 1
    assert ANTIGO in erro


def test_force_push_que_some_com_teste_reprova(repo):
    """O "before" existe mas não é ancestral: vale a diferença entre as pontas."""
    antes = _main_anda(repo)
    repo.escrever(CODIGO, "VALOR = 2\n")
    depois = repo.commit("historia reescrita sem o teste")

    _, codigo, erro = repo.lock_check("push", antes, depois)

    assert codigo == 1
    assert DA_MAIN in erro


@pytest.mark.parametrize("antes", [SHA_ZERADO, SHA_INEXISTENTE])
def test_push_sem_o_sha_anterior_cai_para_o_pai_do_head(repo, antes):
    repo.escrever(CODIGO, "VALOR = 2\n")
    depois = repo.commit("muda o codigo")

    coletados, codigo, erro = repo.lock_check("push", antes, depois)

    assert coletados == [f"M\t{CODIGO}"]
    assert codigo == 0, erro


def test_checkout_traz_o_historico_inteiro_para_achar_o_merge_base():
    assert _passos()["Checkout"]["with"]["fetch-depth"] == 0
