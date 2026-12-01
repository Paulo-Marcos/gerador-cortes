"""O Dependabot resolve o backend no Python mínimo que o projeto promete (D-1261).

Sem versão declarada, o Dependabot usa o Python mais novo que ele tem (3.15 em
dez/2026). Nele o matplotlib, que vem pelo pyannote.audio da diarização, não
tem wheel: o pip-compile tenta compilá-lo do fonte, o build baixa o freetype de
um host que o proxy do Dependabot não libera, e o job "Dependabot Updates" fica
vermelho na `main` (`dependency_file_not_resolvable` em httpx, pyyaml,
sqlalchemy e pyannote-audio). Quando o job passava, o lock saía com
`numpy==2.5.3`, que exige Python 3.12, e o CI de 3.11 reprovava o PR.

O `backend/.python-version` diz ao Dependabot qual Python usar. Ele precisa ser
o piso: o mesmo `--python-version` com que os três locks são gerados e a menor
versão da matriz do CI. Resolvido no piso, o que ele fixa instala em todo
Python suportado; resolvido acima, pode fixar o que o piso não instala.
"""

import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
RAIZ = BACKEND.parent
LOCKS = ("requirements.txt", "requirements-dev.txt", "requirements-diarizacao.txt")


def _versao_declarada() -> str:
    linhas = (BACKEND / ".python-version").read_text(encoding="utf-8").splitlines()
    return next(linha.strip() for linha in linhas if linha.strip())


def _python_do_lock(nome: str) -> str:
    cabecalho = (BACKEND / nome).read_text(encoding="utf-8")[:500]
    achado = re.search(r"--python-version (\d+\.\d+)", cabecalho)
    assert achado, f"{nome}: o cabeçalho não traz --python-version"
    return achado[1]


def _piso_da_matriz_do_ci() -> str:
    ci = (RAIZ / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    achado = re.search(r"^\s+python: \[([^\]]+)\]", ci, re.MULTILINE)
    assert achado, "ci.yml: matriz de Python do job backend não encontrada"
    versoes = re.findall(r"\d+\.\d+", achado[1])
    return min(versoes, key=lambda v: tuple(int(p) for p in v.split(".")))


def test_o_backend_declara_o_python_em_versao_menor():
    # O Dependabot completa "3.11" para "3.11.*" e escolhe o 3.11 que ele tem.
    assert re.fullmatch(r"\d+\.\d+", _versao_declarada())


def test_o_python_declarado_e_o_mesmo_com_que_os_locks_sao_gerados():
    declarada = _versao_declarada()
    for nome in LOCKS:
        assert _python_do_lock(nome) == declarada, nome


def test_o_python_declarado_e_o_piso_da_matriz_do_ci():
    assert _versao_declarada() == _piso_da_matriz_do_ci()
