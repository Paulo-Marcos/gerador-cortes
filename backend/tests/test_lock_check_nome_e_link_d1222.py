"""O Lock Check vê o teste travado mesmo com nome fora do comum ou trocado por link (D-1222).

Duas brechas deixavam um teste travado mudar sem `[unlock:...]`:

1. o git entrega nome com acento entre aspas e em octal (`core.quotePath`), e a
   linha entre aspas não casava com padrão nenhum do registro;
2. trocar o arquivo por um symlink tem status `T`, fora do `--diff-filter`.

As duas valiam para o CI (`lock-check.yml`) e para o hook `commit-msg`. As
entradas esquisitas vão direto no índice (`update-index --cacheinfo`): assim o
symlink e o nome que o NTFS recusa existem também no Windows.
"""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Callable

import pytest

from tests.test_lock_check_merge_base_d1220 import ANTIGO, CHECK_LOCK, CODIGO, MARCA, Repo

pytestmark = pytest.mark.integration

ARQUIVO = "100644"
LINK = "120000"

# Em UTF-8, "Á" termina no byte 0x81, que a cp1252 do Windows nem decodifica.
ACENTUADO = "backend/tests/test_Ável_ação.py"
# Só o padrão `*.test.ts` pega estes: cortar ou deixar o nome entre aspas solta o arquivo.
COM_SEPARADOR_UNICODE = "frontend/src/antes\u2028depois.test.ts"
# Aspas e tab o git cita mesmo com `core.quotePath=false`; o Linux aceita os dois.
COM_ASPAS = 'frontend/src/com"aspas.test.ts'
COM_TAB = "frontend/src/com\ttab.test.ts"

NOMES_FORA_DO_COMUM = [ACENTUADO, COM_SEPARADOR_UNICODE, COM_ASPAS, COM_TAB]


@pytest.fixture
def repo(tmp_path, monkeypatch) -> Repo:
    # Só o stderr do check em UTF-8. `PYTHONUTF8` esconderia o hook lendo o git
    # na cp1252.
    monkeypatch.setenv("PYTHONIOENCODING", "utf-8")
    repo = Repo(tmp_path)
    # Sem isto, o git do Windows recusa aspas e tab no índice.
    repo.git("config", "core.protectNTFS", "false")
    repo.escrever(CODIGO, "VALOR = 1\n")
    repo.git("add", "--all")
    for caminho in [ANTIGO, *NOMES_FORA_DO_COMUM]:
        _no_indice(repo, ARQUIVO, caminho, "original\n")
    repo.git("commit", "--quiet", "-m", "base")
    repo.git("checkout", "--quiet", "-b", "pr")
    return repo


def _no_indice(repo: Repo, modo: str, caminho: str, conteudo: str) -> None:
    rascunho = repo.fora / "blob"
    rascunho.write_bytes(conteudo.encode("utf-8"))
    blob = repo.git("hash-object", "-w", rascunho.as_posix())
    repo.git("update-index", "--add", "--cacheinfo", f"{modo},{blob},{caminho}")


def _modificar(caminho: str) -> Callable[[Repo], None]:
    return lambda repo: _no_indice(repo, ARQUIVO, caminho, "outro\n")


def _trocar_por_link(caminho: str) -> Callable[[Repo], None]:
    return lambda repo: _no_indice(repo, LINK, caminho, "../outro_lugar.py")


# (mexida, como o caminho aparece na recusa)
BRECHAS = {
    "acentuado": (_modificar(ACENTUADO), ACENTUADO),
    "separador-unicode": (_modificar(COM_SEPARADOR_UNICODE), r"antes\u2028depois.test.ts"),
    "aspas": (_modificar(COM_ASPAS), COM_ASPAS),
    "tab": (_modificar(COM_TAB), r"com\ttab.test.ts"),
    "link": (_trocar_por_link(ANTIGO), ANTIGO),
    "link-com-acento": (_trocar_por_link(ACENTUADO), ACENTUADO),
}


def _commitar_o_indice(repo: Repo, mensagem: str) -> str:
    # `repo.commit` faz `add --all`, que desfaria o que só existe no índice.
    repo.git("commit", "--quiet", "-m", mensagem)
    return repo.git("rev-parse", "HEAD")


def _hook(repo: Repo, mensagem: str) -> subprocess.CompletedProcess[str]:
    arquivo = repo.fora / "mensagem"
    arquivo.write_text(mensagem, encoding="utf-8")
    return subprocess.run(
        [sys.executable, str(CHECK_LOCK), "hook", str(arquivo)],
        cwd=repo.pasta,
        env=repo.ambiente,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )


@pytest.mark.parametrize("evento", ["pull_request", "push"])
@pytest.mark.parametrize("brecha", BRECHAS)
def test_ci_reprova_sem_marca(repo, evento, brecha):
    mexer, na_recusa = BRECHAS[brecha]
    base = repo.git("rev-parse", "HEAD")
    mexer(repo)
    head = _commitar_o_indice(repo, "mexe no teste")

    _, codigo, erro = repo.lock_check(evento, base, head)

    assert codigo == 1, erro
    assert na_recusa in erro
    assert "operacao: modify" in erro


@pytest.mark.parametrize("evento", ["pull_request", "push"])
@pytest.mark.parametrize("brecha", BRECHAS)
def test_ci_passa_com_marca(repo, evento, brecha):
    mexer, _ = BRECHAS[brecha]
    base = repo.git("rev-parse", "HEAD")
    mexer(repo)
    head = _commitar_o_indice(repo, f"mexe no teste\n\n{MARCA}")

    coletados, codigo, erro = repo.lock_check(evento, base, head)

    assert codigo == 0, erro
    assert len(coletados) == 1


# O `core.quotePath` é de cada máquina: o hook não pode depender dele.
@pytest.mark.parametrize("quote_path", ["true", "false"])
@pytest.mark.parametrize("brecha", BRECHAS)
def test_hook_reprova_sem_marca_e_passa_com_marca(repo, brecha, quote_path):
    repo.git("config", "core.quotePath", quote_path)
    mexer, na_recusa = BRECHAS[brecha]
    mexer(repo)

    sem_marca = _hook(repo, "mexe no teste")
    com_marca = _hook(repo, f"mexe no teste\n\n{MARCA}")

    assert sem_marca.returncode == 1, sem_marca.stderr
    assert na_recusa in sem_marca.stderr
    assert "operacao: modify" in sem_marca.stderr
    assert com_marca.returncode == 0, com_marca.stderr


def test_nome_com_quebra_de_linha_nao_escreve_linha_propria_no_log(repo):
    """Linha começando com `::` no log do Actions é comando do runner."""
    nome = "frontend/src/a\n::error::forjado.test.ts"
    _no_indice(repo, ARQUIVO, nome, "original\n")
    base = _commitar_o_indice(repo, "teste novo")
    _no_indice(repo, ARQUIVO, nome, "outro\n")
    head = _commitar_o_indice(repo, "mexe no teste")

    _, codigo, erro = repo.lock_check("pull_request", base, head)

    assert codigo == 1, erro
    assert not any(linha.lstrip().startswith("::") for linha in erro.splitlines())


@pytest.mark.parametrize("caminho", [ACENTUADO.replace("Ável", "novo"), "frontend/src/ação.ts"])
def test_arquivo_novo_ou_codigo_com_acento_continua_livre(repo, caminho):
    base = repo.git("rev-parse", "HEAD")
    _no_indice(repo, ARQUIVO, caminho, "novo\n")
    no_hook = _hook(repo, "arquivo novo")
    head = _commitar_o_indice(repo, "arquivo novo")

    _, codigo, erro = repo.lock_check("pull_request", base, head)

    assert no_hook.returncode == 0, no_hook.stderr
    assert codigo == 0, erro
