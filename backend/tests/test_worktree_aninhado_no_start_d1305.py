"""O start do DEV poupa os worktrees aninhados e informa a porta do Studio (D-1305).

Dois defeitos anteriores dos scripts de start, achados na auditoria da D-1304:

1. O app do Claude cria os worktrees das sessões DENTRO do checkout principal,
   em `.claude\\worktrees\\<nome>`. O caminho deles passa a fronteira da pasta que
   a D-1302 pôs na `Test-CortadorProcess`, então subir o `dev.ps1` (ou rodar o
   `clean-dev.ps1`) na árvore principal encerrava os servidores das sessões. O
   critério agora é o do `pertence_ao_checkout` do `bin/servidores.py`.
2. O `dev.ps1` sobe o Studio em `$RemotionPort`, mas não dizia a porta ao
   backend, que montava a URL do botão "Abrir no Remotion Studio" com o padrão
   3200 — a porta da PROD.

Os dois são provados rodando o código de verdade, tirado do script pelo AST.

Pedido → teste:
- worktree aninhado não é da árvore principal → `test_aninhado_nao_e_da_arvore_principal`;
- worktree aninhado é dono de si mesmo → `test_aninhado_e_dono_dos_proprios_processos`;
- o que já era da árvore principal segue sendo → `test_arvore_principal_segue_dona_do_que_e_dela`;
- os três critérios (dois scripts e o Python) concordam → `test_mesmo_criterio_do_servidores_py`;
- o backend recebe a porta do Studio → `test_backend_recebe_a_porta_do_studio`.
"""

import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from app.config import Settings

RAIZ = Path(__file__).resolve().parents[2]
SCRIPTS = ["dev.ps1", "clean-dev.ps1"]

DEV = r"C:\DEV\gerador-cortes"
ANINHADO = rf"{DEV}\.claude\worktrees\silly-turing-d5f084"
OUTRO_ANINHADO = rf"{DEV}\.claude\worktrees\brave-bartik-0f82da"

POWERSHELL = shutil.which("powershell") or shutil.which("pwsh")

# (linha de comando, caminho do executável)
DO_ANINHADO = [
    (
        rf'"{ANINHADO}\backend\.venv\Scripts\python.exe" -m uvicorn app.main:app --app-dir "{ANINHADO}\backend"',
        rf"{ANINHADO}\backend\.venv\Scripts\python.exe",
    ),
    (
        rf'node "{ANINHADO}\video-renderer\native_worker.js"',
        r"C:\Program Files\nodejs\node.exe",
    ),
    (rf"node {ANINHADO}/frontend/node_modules/vite/bin/vite.js --port 4391".replace("\\", "/"), ""),
    (rf"NODE {ANINHADO}\x.js".upper(), ""),
    ("", rf"{ANINHADO}\backend\.venv\Scripts\python.exe"),
]

DA_ARVORE_PRINCIPAL = [
    (rf'node "{DEV}\video-renderer\native_worker.js"', ""),
    (rf"python {DEV}", ""),
    ("", rf"{DEV}\backend\.venv\Scripts\python.exe"),
    # Só `.claude\worktrees\` é de outra sessão; `.claude\` em si é do checkout.
    (rf"python {DEV}\.claude\hooks\x.py", ""),
    # O caminho da árvore principal fora do worktree ainda prova a posse.
    (rf"node {ANINHADO}\x.js --raiz {DEV}\backend", ""),
]

precisa_de_powershell = pytest.mark.skipif(
    POWERSHELL is None, reason="precisa do PowerShell (powershell ou pwsh) no PATH"
)


def _rodar_powershell(corpo: str, tmp_path: Path):
    """Roda o corpo num processo à parte e devolve o JSON que ele escreveu."""
    lancador = tmp_path / "lancador.ps1"
    lancador.write_text(f"$ErrorActionPreference = 'Stop'\n{corpo}", encoding="utf-8-sig")
    resultado = subprocess.run(
        [POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(lancador)],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert resultado.returncode == 0, resultado.stderr
    return json.loads(resultado.stdout)


def _respostas_da_funcao(
    script: str, base: str, casos: list[tuple[str, str]], tmp_path: Path
) -> list[bool]:
    """Roda a `Test-CortadorProcess` do script, com `$BASE` em `base`, para cada caso."""
    entrada = tmp_path / "casos.json"
    entrada.write_text(
        json.dumps([{"linha": linha, "exe": exe} for linha, exe in casos]), encoding="utf-8"
    )
    return _rodar_powershell(
        f"""
$ast = [System.Management.Automation.Language.Parser]::ParseFile('{RAIZ / script}', [ref]$null, [ref]$null)
$funcao = $ast.Find({{
    param($n)
    $n -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq 'Test-CortadorProcess'
}}, $true)
if (-not $funcao) {{ throw 'Test-CortadorProcess nao encontrada' }}
$BASE = '{base}'
. ([scriptblock]::Create($funcao.Extent.Text))
$casos = Get-Content -Raw -Encoding UTF8 '{entrada}' | ConvertFrom-Json
$respostas = @(foreach ($caso in $casos) {{
    [bool](Test-CortadorProcess -CommandLine $caso.linha -ExecutablePath $caso.exe)
}})
[Console]::Out.Write((ConvertTo-Json -InputObject $respostas -Compress))
""",
        tmp_path,
    )


def _ambiente_do_backend(porta_do_studio: int, tmp_path: Path) -> dict[str, str]:
    """As `EnvVars` do serviço `backend`, da lista `$services` que o dev.ps1 monta.

    O `$BASE` é a raiz de verdade: a lista usa `Join-Path`, que recusa um drive
    inexistente, e o `C:\\` não existe no Linux do CI.
    """
    return _rodar_powershell(
        f"""
$ast = [System.Management.Automation.Language.Parser]::ParseFile('{RAIZ / "dev.ps1"}', [ref]$null, [ref]$null)
$lista = $ast.Find({{
    param($n)
    $n -is [System.Management.Automation.Language.AssignmentStatementAst] -and $n.Left.Extent.Text -eq '$services'
}}, $true)
if (-not $lista) {{ throw 'a lista de servicos nao foi encontrada' }}
$BASE = '{RAIZ}'; $CMD = 'cmd.exe'; $PythonExe = 'python.exe'; $LogLevel = 'disabled'
$BackendPort = 8047; $FrontendPort = 4347; $RemotionPort = {porta_do_studio}; $WorkerPort = 3047
. ([scriptblock]::Create($lista.Extent.Text))
$backend = $services | Where-Object {{ $_.Name -eq 'backend' }}
[Console]::Out.Write((ConvertTo-Json -InputObject $backend.EnvVars -Compress))
""",
        tmp_path,
    )


def _casos_com_resposta(casos, respostas, resposta: bool):
    return [caso for caso, r in zip(casos, respostas, strict=True) if r is resposta]


@precisa_de_powershell
@pytest.mark.integration  # sobe o PowerShell de verdade
@pytest.mark.parametrize("script", SCRIPTS)
def test_aninhado_nao_e_da_arvore_principal(script, tmp_path):
    respostas = _respostas_da_funcao(script, DEV, DO_ANINHADO, tmp_path)
    assert _casos_com_resposta(DO_ANINHADO, respostas, True) == []


@precisa_de_powershell
@pytest.mark.integration  # sobe o PowerShell de verdade
@pytest.mark.parametrize("script", SCRIPTS)
def test_aninhado_e_dono_dos_proprios_processos(script, tmp_path):
    respostas = _respostas_da_funcao(script, ANINHADO, DO_ANINHADO, tmp_path)
    assert _casos_com_resposta(DO_ANINHADO, respostas, False) == []
    # E só dos próprios: nem os do vizinho, nem os da árvore que o contém.
    respostas = _respostas_da_funcao(script, OUTRO_ANINHADO, DO_ANINHADO, tmp_path)
    assert _casos_com_resposta(DO_ANINHADO, respostas, True) == []
    so_da_arvore = [caso for caso in DA_ARVORE_PRINCIPAL if ANINHADO not in caso[0]]
    respostas = _respostas_da_funcao(script, ANINHADO, so_da_arvore, tmp_path)
    assert _casos_com_resposta(so_da_arvore, respostas, True) == []


@precisa_de_powershell
@pytest.mark.integration  # sobe o PowerShell de verdade
@pytest.mark.parametrize("script", SCRIPTS)
def test_arvore_principal_segue_dona_do_que_e_dela(script, tmp_path):
    respostas = _respostas_da_funcao(script, DEV, DA_ARVORE_PRINCIPAL, tmp_path)
    assert _casos_com_resposta(DA_ARVORE_PRINCIPAL, respostas, False) == []


@precisa_de_powershell
@pytest.mark.integration  # sobe o PowerShell de verdade
@pytest.mark.parametrize("script", SCRIPTS)
def test_mesmo_criterio_do_servidores_py(script, tmp_path):
    """O start e o `stop-dev` decidem a posse igual: um não encerra o que o outro poupa."""
    spec = importlib.util.spec_from_file_location("servidores", RAIZ / "bin" / "servidores.py")
    servidores = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(servidores)

    casos = [(linha, "") for linha, _ in DO_ANINHADO + DA_ARVORE_PRINCIPAL if linha]
    for base in (DEV, ANINHADO):
        esperado = [servidores.pertence_ao_checkout(linha, base) for linha, _ in casos]
        assert _respostas_da_funcao(script, base, casos, tmp_path) == esperado


@precisa_de_powershell
@pytest.mark.integration  # sobe o PowerShell de verdade
def test_backend_recebe_a_porta_do_studio(monkeypatch, tmp_path):
    ambiente = _ambiente_do_backend(3247, tmp_path)
    monkeypatch.delenv("REMOTION_STUDIO_PORT", raising=False)
    for nome, valor in ambiente.items():
        monkeypatch.setenv(nome, valor)
    # Lido pelo backend de verdade: um nome de variável errado cairia no padrão.
    assert Settings(_env_file=None).remotion_studio_port == 3247
