"""O `dev.ps1` da árvore principal não encerra os servidores dos worktrees (D-1302).

`Test-CortadorProcess` decide se um processo é deste checkout, e só os que ela
aceita são encerrados pelo `Clear-DevEnvironment` (a cada `.\\dev.ps1`) e pelo
`clean-dev.ps1` (chamado pelo `parar-app.vbs` e pelo `iniciar-app.ps1`). Ela
casava o caminho como texto solto, `-like "*$BASE*"`, e `C:\\DEV\\gerador-cortes`
é o começo de `C:\\DEV\\gerador-cortes-worktrees\\<id>`: subir o app na árvore
principal derrubava o Vite e o backend que um agente tinha de pé num worktree.

O caminho agora casa até a FRONTEIRA da pasta — seguido de barra, aspas, espaço
ou fim do texto —, o mesmo critério de `pertence_ao_checkout` no
`bin/servidores.py` (PR #548).

Pedido → teste:
- processo que só cita o worktree não é do checkout → `test_*_nao_e_do_checkout`
  (a função de verdade, carregada de cada script pelo AST e rodada no PowerShell);
- processo do checkout continua sendo → `test_*_e_do_checkout`;
- o FFmpeg, filtrado à parte, passa pelo mesmo critério →
  `test_nenhuma_posse_por_texto_solto`.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
SCRIPTS = ["dev.ps1", "clean-dev.ps1"]

DEV = r"C:\DEV\gerador-cortes"
PROD = r"C:\PRD\gerador-cortes"
WORKTREE = r"C:\DEV\gerador-cortes-worktrees\d-1302-x"
# O worktree pelo caminho que o processo-de-trabalho.md manda criar.
WORKTREE_VIZINHO = r"C:\DEV\gerador-cortes-d1302"

POWERSHELL = shutil.which("powershell") or shutil.which("pwsh")

# (linha de comando, caminho do executável)
DO_CHECKOUT = [
    (
        rf'"{DEV}\backend\.venv\Scripts\python.exe" -m uvicorn app.main:app --app-dir "{DEV}\backend"',
        "",
    ),
    (rf'node "{DEV}\video-renderer\native_worker.js"', r"C:\Program Files\nodejs\node.exe"),
    (r"node c:/dev/GERADOR-CORTES/frontend/node_modules/vite/bin/vite.js --port 4300", ""),
    (rf'python "{DEV}"', ""),
    (rf"python {DEV}", ""),
    ("", rf"{DEV}\backend\.venv\Scripts\python.exe"),
]

FORA_DO_CHECKOUT = [
    # O worktree começa com o mesmo texto do DEV: só a fronteira da pasta separa.
    (rf"node {WORKTREE}\frontend\node_modules\vite\bin\vite.js --port 4391", ""),
    (
        rf'"{WORKTREE}\backend\.venv\Scripts\python.exe" -m uvicorn app.main:app --app-dir "{WORKTREE}\backend"',
        rf"{WORKTREE}\backend\.venv\Scripts\python.exe",
    ),
    (rf'node "{WORKTREE_VIZINHO}\video-renderer\native_worker.js"', ""),
    ("", rf"{WORKTREE_VIZINHO}\backend\.venv\Scripts\python.exe"),
    (rf"python {PROD}\bin\frontend_prd.py servir --porta 4300", ""),
    (r"node C:\Users\paulo\BolsoFundo\server.js", ""),
    ("node vite --port 4300", ""),
    ("", ""),
]

precisa_de_powershell = pytest.mark.skipif(
    POWERSHELL is None, reason="precisa do PowerShell (powershell ou pwsh) no PATH"
)


def _respostas_da_funcao(script: str, casos: list[tuple[str, str]], tmp_path: Path) -> list[bool]:
    """Roda a `Test-CortadorProcess` do script, com `$BASE` no DEV, para cada caso."""
    entrada = tmp_path / "casos.json"
    entrada.write_text(
        json.dumps([{"linha": linha, "exe": exe} for linha, exe in casos]), encoding="utf-8"
    )
    lancador = tmp_path / "lancador.ps1"
    lancador.write_text(
        f"""
$ErrorActionPreference = 'Stop'
$ast = [System.Management.Automation.Language.Parser]::ParseFile('{RAIZ / script}', [ref]$null, [ref]$null)
$funcao = $ast.Find({{
    param($n)
    $n -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq 'Test-CortadorProcess'
}}, $true)
if (-not $funcao) {{ throw 'Test-CortadorProcess nao encontrada' }}
$BASE = '{DEV}'
. ([scriptblock]::Create($funcao.Extent.Text))
$casos = Get-Content -Raw -Encoding UTF8 '{entrada}' | ConvertFrom-Json
$respostas = @(foreach ($caso in $casos) {{
    [bool](Test-CortadorProcess -CommandLine $caso.linha -ExecutablePath $caso.exe)
}})
[Console]::Out.Write((ConvertTo-Json -InputObject $respostas -Compress))
""",
        encoding="utf-8-sig",
    )
    resultado = subprocess.run(
        [POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(lancador)],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert resultado.returncode == 0, resultado.stderr
    return json.loads(resultado.stdout)


@precisa_de_powershell
@pytest.mark.integration  # sobe o PowerShell de verdade
@pytest.mark.parametrize("script", SCRIPTS)
def test_processo_do_worktree_nao_e_do_checkout(script, tmp_path):
    respostas = _respostas_da_funcao(script, FORA_DO_CHECKOUT, tmp_path)
    aceitos = [caso for caso, sim in zip(FORA_DO_CHECKOUT, respostas, strict=True) if sim]
    assert aceitos == []


@precisa_de_powershell
@pytest.mark.integration  # sobe o PowerShell de verdade
@pytest.mark.parametrize("script", SCRIPTS)
def test_processo_do_proprio_checkout_e_do_checkout(script, tmp_path):
    respostas = _respostas_da_funcao(script, DO_CHECKOUT, tmp_path)
    recusados = [caso for caso, sim in zip(DO_CHECKOUT, respostas, strict=True) if not sim]
    assert recusados == []


def _sem_comentarios(script: str) -> str:
    texto = (RAIZ / script).read_text(encoding="utf-8-sig")
    return re.sub(r"^[ \t]*#.*$", "", texto, flags=re.MULTILINE)


@pytest.mark.parametrize("script", SCRIPTS)
def test_nenhuma_posse_por_texto_solto(script):
    """Toda decisão de posse passa pela `Test-CortadorProcess`, inclusive a do FFmpeg.

    Um `-like "*$BASE*"` em qualquer outro ponto reabre o defeito por fora da função.
    """
    assert not re.search(r"-like\s+\"\*\$BASE\*\"", _sem_comentarios(script))
