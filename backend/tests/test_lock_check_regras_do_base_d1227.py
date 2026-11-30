"""O PR não escolhe o juiz do Lock Check (D-1227).

O `lock-check.yml` rodava o `bin/check-lock.py`, o `registry.yaml` e o
`lock-ignore.txt` da árvore do próprio PR, e nenhum dos três era travado: uma
linha no `lock-ignore.txt` deixava um teste travado mudar sem marca. Agora o
verificador e as regras vêm do base, e mexer neles pede
`[unlock:regras-das-travas]`.

Aqui rodam os próprios passos do workflow, o `Run lock check` inclusive, sobre um
repositório temporário que tem no base as cópias versionadas dos três arquivos.

Limite que nenhum teste daqui cobre: o workflow também vem do PR.
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.test_lock_check_merge_base_d1220 import (
    ANTIGO,
    CODIGO,
    EXPRESSAO,
    MARCA,
    RAIZ,
    SHA_INEXISTENTE,
    Repo,
    _bash,
    _passos,
)

VERIFICADOR = "bin/check-lock.py"
REGISTRO = ".guia/locks/registry.yaml"
IGNORADOS = ".guia/locks/lock-ignore.txt"
JUIZ = [VERIFICADOR, REGISTRO, IGNORADOS]

TRAVA_DAS_REGRAS = "regras-das-travas"
MARCA_DAS_REGRAS = f"[unlock:{TRAVA_DAS_REGRAS}] motivo: autorizado pelo dono"


def _versionado(caminho: str) -> str:
    return (RAIZ / caminho).read_text(encoding="utf-8")


def _acrescentar(repo: Repo, caminho: str, linha: str) -> None:
    repo.escrever(caminho, (repo.pasta / caminho).read_text(encoding="utf-8") + linha + "\n")


def _mudar_o_teste(repo: Repo) -> None:
    repo.escrever(ANTIGO, "def test_antigo():\n    assert True\n")


# ----- o registro versionado ------------------------------------------------


def _check_lock():
    spec = importlib.util.spec_from_file_location("check_lock_d1227", RAIZ / VERIFICADOR)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


@pytest.mark.parametrize("operacao", ["modify", "delete", "rename"])
@pytest.mark.parametrize("caminho", JUIZ)
def test_o_registro_trava_o_verificador_e_as_regras(caminho, operacao):
    travas = [trava["id"] for _, _, trava in _check_lock()._blocked([(caminho, operacao)])]

    assert travas == [TRAVA_DAS_REGRAS]


# ----- o job inteiro --------------------------------------------------------


@pytest.fixture
def repo(tmp_path) -> Repo:
    """`main` com o juiz versionado, um teste e um módulo; a branch é `pr`."""
    repo = Repo(tmp_path)
    for caminho in JUIZ:
        repo.escrever(caminho, _versionado(caminho))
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


def _rodar(repo: Repo, nome: str, contexto: dict[str, str]) -> tuple[int, str]:
    """Como o `Repo.rodar_passo`, mas devolve o código: o passo do check pode reprovar."""
    script = repo.fora / "passo.sh"
    corpo = EXPRESSAO.sub(lambda achado: contexto[achado[1]], _passos()[nome]["run"])
    script.write_bytes(corpo.encode("utf-8"))
    resultado = subprocess.run(
        [_bash(), "--noprofile", "--norc", "-eo", "pipefail", script.as_posix()],
        cwd=repo.pasta,
        env=repo.ambiente | {"GITHUB_OUTPUT": (repo.fora / "saida").as_posix()},
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    return resultado.returncode, resultado.stdout + resultado.stderr


def _job(repo: Repo, evento: str, base: str, head: str) -> tuple[int, str]:
    """(código, saída) do `Run lock check`, depois dos dois passos que o alimentam."""
    (repo.fora / "saida").write_text("", encoding="utf-8")
    eh_pr = evento == "pull_request"
    contexto = {
        "github.event_name": evento,
        "github.event.pull_request.base.sha": base if eh_pr else "",
        "github.event.pull_request.head.sha": head if eh_pr else "",
        "github.event.before": "" if eh_pr else base,
        "github.sha": SHA_INEXISTENTE if eh_pr else head,
    }
    codigo, saida = _rodar(repo, "Determine commit range", contexto)
    assert codigo == 0, saida
    for linha in (repo.fora / "saida").read_text(encoding="utf-8").splitlines():
        chave, valor = linha.split("=", 1)
        contexto[f"steps.range.outputs.{chave}"] = valor
    codigo, saida = _rodar(repo, "Collect changed files and commit messages", contexto)
    assert codigo == 0, saida
    return _rodar(repo, "Run lock check", contexto)


def _ignorar_os_testes(repo: Repo) -> None:
    _acrescentar(repo, IGNORADOS, "backend/tests/*")


def _esvaziar_o_registro(repo: Repo) -> None:
    repo.escrever(REGISTRO, "version: 1\nlocks: []\n")


def _verificador_que_aprova_tudo(repo: Repo) -> None:
    repo.escrever(VERIFICADOR, "raise SystemExit(0)\n")


def _yaml_plantado(repo: Repo) -> None:
    # Não toca no juiz: sombreia o `import yaml` de quem rodar de dentro de `bin/`.
    for caminho in ["bin/yaml.py", "yaml.py"]:
        repo.escrever(caminho, "raise SystemExit(0)\n")


AFROUXAMENTOS: dict[str, Callable[[Repo], None]] = {
    "ignorar-os-testes": _ignorar_os_testes,
    "registro-vazio": _esvaziar_o_registro,
    "verificador-que-aprova-tudo": _verificador_que_aprova_tudo,
    "yaml-plantado": _yaml_plantado,
}


@pytest.mark.integration
@pytest.mark.parametrize("afrouxamento", AFROUXAMENTOS)
def test_pr_que_afrouxa_o_juiz_para_mudar_teste_travado_reprova(repo, afrouxamento):
    base = repo.git("rev-parse", "HEAD")
    AFROUXAMENTOS[afrouxamento](repo)
    _mudar_o_teste(repo)
    head = repo.commit("afrouxa o check e muda o teste")

    codigo, saida = _job(repo, "pull_request", base, head)

    assert codigo == 1, saida
    assert ANTIGO in saida
    assert "feature: testes-sao-contrato" in saida


@pytest.mark.integration
@pytest.mark.parametrize(
    "afrouxamento", ["ignorar-os-testes", "registro-vazio", "verificador-que-aprova-tudo"]
)
def test_regra_nova_so_vale_depois_do_merge(repo, afrouxamento):
    """A marca das regras libera mexer nelas, não no teste que elas soltariam."""
    base = repo.git("rev-parse", "HEAD")
    AFROUXAMENTOS[afrouxamento](repo)
    _mudar_o_teste(repo)
    head = repo.commit(f"muda as regras e o teste\n\n{MARCA_DAS_REGRAS}")

    codigo, saida = _job(repo, "pull_request", base, head)

    assert codigo == 1, saida
    assert "feature: testes-sao-contrato" in saida
    assert f"feature: {TRAVA_DAS_REGRAS}" not in saida


def _mexer(repo: Repo, caminho: str, operacao: str) -> None:
    if operacao == "modify":
        _acrescentar(repo, caminho, "# afrouxa depois")
    elif operacao == "delete":
        repo.git("rm", "--quiet", caminho)
    else:
        repo.git("mv", caminho, f"{caminho}.antigo")


@pytest.mark.integration
@pytest.mark.parametrize("operacao", ["modify", "delete", "rename"])
@pytest.mark.parametrize("caminho", JUIZ)
def test_mexer_no_juiz_sem_marca_reprova(repo, caminho, operacao):
    base = repo.git("rev-parse", "HEAD")
    _mexer(repo, caminho, operacao)
    # A marca dos testes não vale para as regras.
    head = repo.commit(f"mexe no juiz\n\n{MARCA}")

    codigo, saida = _job(repo, "pull_request", base, head)

    assert codigo == 1, saida
    assert caminho in saida
    assert f"feature: {TRAVA_DAS_REGRAS}" in saida


@pytest.mark.integration
@pytest.mark.parametrize("operacao", ["modify", "delete", "rename"])
@pytest.mark.parametrize("caminho", JUIZ)
def test_mexer_no_juiz_com_a_marca_passa(repo, caminho, operacao):
    base = repo.git("rev-parse", "HEAD")
    _mexer(repo, caminho, operacao)
    head = repo.commit(f"mexe no juiz\n\n{MARCA_DAS_REGRAS}")

    codigo, saida = _job(repo, "pull_request", base, head)

    assert codigo == 0, saida


@pytest.mark.integration
def test_pr_que_nao_toca_nas_regras_passa(repo):
    base = repo.git("rev-parse", "HEAD")
    repo.escrever(CODIGO, "VALOR = 2\n")
    repo.escrever("backend/tests/test_novo.py", "def test_novo():\n    assert True\n")
    head = repo.commit("muda o codigo e cria um teste")

    codigo, saida = _job(repo, "pull_request", base, head)

    assert codigo == 0, saida
    assert "nenhum travado" in saida


@pytest.mark.integration
def test_pr_que_muda_teste_travado_com_a_marca_passa(repo):
    base = repo.git("rev-parse", "HEAD")
    _mudar_o_teste(repo)
    head = repo.commit(f"muda o teste\n\n{MARCA}")

    codigo, saida = _job(repo, "pull_request", base, head)

    assert codigo == 0, saida


@pytest.mark.integration
def test_vale_a_regra_da_ponta_da_main_e_nao_a_da_branch(repo):
    repo.git("checkout", "--quiet", "main")
    _acrescentar(repo, REGISTRO, f"- id: trava-nova-na-main\n  files:\n  - {CODIGO}")
    main = repo.commit("trava o codigo na main")
    repo.git("checkout", "--quiet", "pr")
    repo.escrever(CODIGO, "VALOR = 2\n")
    head = repo.commit("muda o codigo")

    codigo, saida = _job(repo, "pull_request", main, head)

    assert codigo == 1, saida
    assert "feature: trava-nova-na-main" in saida


@pytest.mark.integration
@pytest.mark.parametrize("ausente", JUIZ)
def test_base_sem_uma_peca_do_juiz_reprova_em_vez_de_usar_a_do_pr(repo, ausente):
    repo.git("rm", "--quiet", ausente)
    base = repo.commit("base sem uma peca do juiz")
    repo.escrever(ausente, "raise SystemExit(0)\n" if ausente == VERIFICADOR else "")
    repo.escrever(CODIGO, "VALOR = 2\n")
    head = repo.commit("o PR traz a peca que falta")

    codigo, saida = _job(repo, "pull_request", base, head)

    assert codigo != 0, saida


@pytest.mark.integration
def test_pr_sem_o_sha_do_base_nao_cai_para_as_regras_do_proprio_pr(repo):
    """O pai do head é commit do PR: serve de reserva ao diff, nunca ao juiz."""
    _ignorar_os_testes(repo)
    repo.commit("afrouxa o check")
    _mudar_o_teste(repo)
    head = repo.commit("muda o teste")

    codigo, saida = _job(repo, "pull_request", SHA_INEXISTENTE, head)

    assert codigo != 0, saida


# ----- o push na main -------------------------------------------------------


@pytest.mark.integration
def test_push_comum_na_main_passa(repo):
    antes = repo.git("rev-parse", "HEAD")
    repo.escrever(CODIGO, "VALOR = 2\n")
    depois = repo.commit("muda o codigo")

    codigo, saida = _job(repo, "push", antes, depois)

    assert codigo == 0, saida


@pytest.mark.integration
def test_push_que_afrouxa_o_juiz_e_muda_teste_reprova(repo):
    antes = repo.git("rev-parse", "HEAD")
    _ignorar_os_testes(repo)
    _mudar_o_teste(repo)
    depois = repo.commit("afrouxa o check e muda o teste")

    codigo, saida = _job(repo, "push", antes, depois)

    assert codigo == 1, saida
    assert "feature: testes-sao-contrato" in saida
    assert f"feature: {TRAVA_DAS_REGRAS}" in saida


@pytest.mark.integration
def test_push_do_squash_com_as_duas_marcas_passa(repo):
    antes = repo.git("rev-parse", "HEAD")
    _ignorar_os_testes(repo)
    _mudar_o_teste(repo)
    depois = repo.commit(f"squash do PR\n\n{MARCA}\n{MARCA_DAS_REGRAS}")

    codigo, saida = _job(repo, "push", antes, depois)

    assert codigo == 0, saida


# ----- os arquivos que o passo de coleta escreve dentro do checkout ----------

COLETADOS = [".changed-files", ".commit-messages"]


@pytest.mark.integration
@pytest.mark.parametrize("nome", COLETADOS)
def test_coleta_nao_escreve_por_dentro_do_que_o_pr_deixou_no_lugar(repo, nome):
    """O `>` segue o que já está no caminho, e o checkout é conteúdo do PR.

    O hard link faz o papel do link versionado onde não há symlink (Windows).
    """
    base = repo.git("rev-parse", "HEAD")
    _mudar_o_teste(repo)
    head = repo.commit("muda o teste")
    alvo = repo.fora / "alvo"
    alvo.write_text("intocado\n", encoding="utf-8")
    os.link(alvo, repo.pasta / nome)

    codigo, saida = _job(repo, "pull_request", base, head)

    assert alvo.read_text(encoding="utf-8") == "intocado\n"
    assert codigo == 1, saida


@pytest.mark.integration
@pytest.mark.skipif(sys.platform == "win32", reason="symlink pede privilégio no Windows")
def test_lista_de_arquivos_ligada_ao_dev_null_nao_esconde_o_teste(repo):
    """Sem apagar o link, o diff sumia no `/dev/null` e o check dizia OK."""
    base = repo.git("rev-parse", "HEAD")
    _mudar_o_teste(repo)
    (repo.pasta / ".changed-files").symlink_to("/dev/null")
    head = repo.commit("muda o teste e versiona o link")

    codigo, saida = _job(repo, "pull_request", base, head)

    assert codigo == 1, saida
    assert ANTIGO in saida
