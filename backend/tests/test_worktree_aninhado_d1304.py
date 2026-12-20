"""O stop-dev da árvore principal não derruba os worktrees aninhados nela (D-1304).

O app do Claude cria os worktrees das sessões DENTRO do checkout principal, em
`C:\\DEV\\gerador-cortes\\.claude\\worktrees\\<nome>`. O caminho deles passa a
fronteira da pasta (`gerador-cortes` seguido de `/`), então a varredura do
`stop-dev.ps1` rodado na árvore principal encerrava os servidores dessas
sessões — e acusava as portas delas como "ainda escuta", saindo com 1.
"""

import importlib.util
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parents[2] / "bin" / "servidores.py"
_spec = importlib.util.spec_from_file_location("servidores", _SCRIPT)
servidores = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(servidores)

DEV = r"C:\DEV\gerador-cortes"
ANINHADO = rf"{DEV}\.claude\worktrees\silly-turing-d5f084"


@pytest.mark.parametrize(
    "linha",
    [
        rf'"{ANINHADO}\backend\.venv\Scripts\python.exe" -m uvicorn app.main:app --app-dir "{ANINHADO}\backend"',
        rf"node {ANINHADO}\video-renderer\native_worker.js",
        r"node c:/dev/GERADOR-CORTES/.claude/worktrees/x/frontend/node_modules/vite/bin/vite.js --port 4391",
    ],
)
def test_processo_do_worktree_aninhado_nao_e_da_arvore_principal(linha):
    assert not servidores.pertence_ao_checkout(linha, DEV)
    assert not servidores.alvo_da_varredura("node.exe", linha, DEV)


def test_o_worktree_aninhado_continua_dono_dos_proprios_processos():
    linha = rf"node {ANINHADO}\video-renderer\native_worker.js"
    assert servidores.pertence_ao_checkout(linha, ANINHADO)


def test_linha_que_cita_os_dois_e_da_arvore_principal():
    # O caminho da árvore principal fora do worktree ainda prova a posse.
    linha = rf"node {ANINHADO}\x.js --raiz {DEV}\backend"
    assert servidores.pertence_ao_checkout(linha, DEV)


def test_pasta_de_nome_parecido_dentro_do_checkout_segue_dele():
    # Só `.claude/worktrees/` é de outra sessão; `.claude/` em si é do checkout.
    assert servidores.pertence_ao_checkout(rf"python {DEV}\.claude\hooks\x.py", DEV)
