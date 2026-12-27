"""A limpeza da árvore principal poupa o ffmpeg do render de um worktree (D-1306).

O `node_modules` de um worktree é uma junção para o da árvore principal, e o Node
resolve a junção: o `ffmpeg.exe` que o Remotion lança num render do worktree
aparece com o caminho da PRINCIPAL. Pelo caminho ele é dela; quem sabe a verdade
é o pai, o worker Node, que cita o worktree. As três varreduras (`dev.ps1`,
`clean-dev.ps1` e `bin/servidores.py`) o encerravam no meio do render.

A mesma tabela de processos passa pelas três varreduras de verdade, com o
encerramento trocado por um anotador: nenhum processo da máquina é tocado.

Pedido → teste:
- o ffmpeg do render do worktree é poupado, e o do próprio checkout e o órfão
  seguem encerrados → `test_varredura_dos_scripts_*`, `test_varredura_do_servidores_*`;
- os três decidem igual → os dois testes acima cobram o mesmo `A_ENCERRAR`;
- os worktrees conhecidos são os que o git registrou → `test_worktrees_*`;
- processo poupado numa porta do projeto é acusado, não ignorado
  → `test_porta_de_processo_poupado_e_acusada`;
- com processos de verdade → `test_processo_real_*`.
"""

import importlib.util
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import psutil
import pytest

RAIZ = Path(__file__).resolve().parents[2]
POWERSHELL = shutil.which("powershell") or shutil.which("pwsh")

_spec = importlib.util.spec_from_file_location("servidores", RAIZ / "bin" / "servidores.py")
servidores = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(servidores)

precisa_de_powershell = pytest.mark.skipif(
    POWERSHELL is None, reason="precisa do PowerShell (powershell ou pwsh) no PATH"
)


# --- os checkouts e a tabela de processos -----------------------------------


def _git(*argumentos) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *map(str, argumentos)],
        check=True,
        capture_output=True,
        timeout=60,
    )


@pytest.fixture
def checkouts(tmp_path):
    """Árvore principal, um worktree irmão e um aninhado, registrados pelo git."""
    principal = tmp_path / "gerador-cortes"
    irmao = tmp_path / "gerador-cortes-worktrees" / "d-1"
    aninhado = principal / ".claude" / "worktrees" / "sessao"
    _git("init", "-q", principal)
    _git("-C", principal, "commit", "-q", "--allow-empty", "-m", "x")
    _git("-C", principal, "worktree", "add", "-q", "-b", "b1", irmao)
    _git("-C", principal, "worktree", "add", "-q", "-b", "b2", aninhado)
    return SimpleNamespace(principal=principal, irmao=irmao, aninhado=aninhado)


def _processos(c) -> list[dict]:
    """(pid, pai, nascimento, nome, linha) de uma máquina com os três checkouts ativos."""
    ffmpeg = c.principal / "video-renderer/node_modules/@remotion/compositor/ffmpeg.exe"
    worker = "video-renderer/native_worker.js"
    cli = "video-renderer/node_modules/@remotion/cli/remotion-cli.js"
    tabela = [
        # A principal: worker -> CLI -> ffmpeg.
        (10, 1, 100, "node.exe", f'node "{c.principal / worker}"'),
        (11, 10, 110, "node.exe", f"node {c.principal / cli} render"),
        (12, 11, 120, "ffmpeg.exe", f"{ffmpeg} -i - -y saida.mov"),
        # Órfãos: o pai morreu; ou o PID dele hoje é de outro, nascido depois.
        (13, 999, 100, "ffmpeg.exe", f"{ffmpeg} -i - -y saida.mov"),
        (14, 20, 50, "ffmpeg.exe", f"{ffmpeg} -i - -y saida.mov"),
        # O Vite da principal, num dev.ps1 que um agente subiu de dentro do worktree.
        (15, 1, 100, "bash.exe", f'bash -c "cd {c.irmao} && subir a principal"'),
        (16, 15, 110, "powershell.exe", f"powershell -Command {c.principal / 'dev.ps1'}"),
        (17, 16, 120, "cmd.exe", "cmd /c npm run dev"),
        (
            18,
            17,
            130,
            "node.exe",
            f"node {c.principal / 'frontend/node_modules/vite/bin/vite.js'}",
        ),
        # O worker da principal, lançado à mão de dentro do worktree: é dela.
        (19, 15, 120, "node.exe", f"node {c.principal / worker}"),
        # O render do worktree irmão. O 23 lê mídia da principal; o 24 é o
        # processo-filho do vitest, também pelo caminho que a junção resolve.
        (20, 1, 100, "node.exe", f"node {c.irmao / worker}"),
        (21, 20, 110, "node.exe", f"node {c.irmao / cli} render"),
        (22, 21, 120, "ffmpeg.exe", f"{ffmpeg} -i - -y saida.mov"),
        (23, 21, 120, "ffmpeg.exe", f"{ffmpeg} -i {c.principal / 'instance/live.mp4'}"),
        (
            24,
            20,
            120,
            "node.exe",
            f"node {c.principal / 'frontend/node_modules/vitest/dist/forks.js'}",
        ),
        # A pasta compartilhada no fim da linha, sem nada depois dela.
        (
            25,
            20,
            120,
            "python.exe",
            f"python servir {c.principal / 'frontend/node_modules'}{os.sep}",
        ),
        (26, 20, 120, "python.exe", f"python servir {c.principal / 'backend/.venv'}"),
        # O render do worktree aninhado em .claude/worktrees.
        (30, 1, 100, "node.exe", f"node {c.aninhado / worker}"),
        (31, 30, 110, "ffmpeg.exe", f"{ffmpeg} -i - -y saida.mov"),
    ]
    campos = ("ProcessId", "ParentProcessId", "Nascimento", "Name", "CommandLine")
    return [dict(zip(campos, linha, strict=True)) for linha in tabela]


A_ENCERRAR = {10, 11, 12, 13, 14, 18, 19}


# --- bin/servidores.py ------------------------------------------------------


class _Processo:
    """O que a varredura usa do `psutil.Process`, lido da tabela."""

    def __init__(self, dados: dict, tabela: dict[int, dict]):
        self._dados, self._tabela, self.pid = dados, tabela, dados["ProcessId"]

    def name(self):
        return self._dados["Name"]

    def cmdline(self):
        return [self._dados["CommandLine"]]

    def parents(self):
        pais, atual = [], self._dados
        while pai := self._tabela.get(atual["ParentProcessId"]):
            # Como o psutil: pai nascido depois do filho é PID reaproveitado.
            if pai["Nascimento"] > atual["Nascimento"]:
                break
            pais.append(_Processo(pai, self._tabela))
            atual = pai
        return pais


def test_varredura_do_servidores_poupa_o_render_do_worktree(checkouts, monkeypatch):
    tabela = {p["ProcessId"]: p for p in _processos(checkouts)}
    encerrados = set()
    monkeypatch.setattr(servidores, "protegidos", set)
    monkeypatch.setattr(servidores, "encerrar_arvore", lambda p: encerrados.add(p.pid))
    servidores.varrer(checkouts.principal, [_Processo(p, tabela) for p in tabela.values()])
    assert encerrados == A_ENCERRAR


def _esperar(condicao, limite_s: float = 20.0):
    fim = time.monotonic() + limite_s
    while time.monotonic() < fim:
        if condicao():
            return
        time.sleep(0.05)
    raise AssertionError("a condição não se cumpriu a tempo")


def test_processo_real_do_worktree_e_poupado_e_o_orfao_encerrado(checkouts):
    """Pai no worktree, filho com o caminho da principal, como no render."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        porta = s.getsockname()[1]
    pacote = checkouts.principal / "video-renderer" / "node_modules" / "pacote"
    pacote.mkdir(parents=True)
    script = checkouts.irmao / "worker.py"
    script.write_text(
        "import os, subprocess, sys, time\n"
        "filho = subprocess.Popen([sys.executable, '-m', 'http.server', sys.argv[1],"
        " '--bind', '127.0.0.1', '--directory', sys.argv[2]])\n"
        "print(os.getpid(), filho.pid, flush=True)\n"
        "time.sleep(120)\n",
        encoding="utf-8",
    )
    lancado = subprocess.Popen(
        [sys.executable, str(script), str(porta), str(pacote)],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    pid_do_pai, pid_do_filho = map(int, lancado.stdout.readline().split())
    pai, filho = psutil.Process(pid_do_pai), psutil.Process(pid_do_filho)
    familia = [pai, filho, *filho.children(recursive=True)]
    try:
        _esperar(lambda: servidores.escutando(porta))
        assert servidores.varrer(checkouts.principal, [filho]) == []
        assert filho.is_running()
        # Poupado na varredura, não pode ser acusado como sobra nossa no fim.
        assert porta not in [p for p, _, _ in servidores.portas_do_checkout(checkouts.principal)]

        pai.kill()
        pai.wait(timeout=10)
        assert len(servidores.varrer(checkouts.principal, [filho])) == 1
        _esperar(lambda: not servidores.escutando(porta))
    finally:
        for processo in familia:
            try:
                # O psutil não confere mais o PID de quem ele já viu morto.
                if processo.is_running():
                    processo.kill()
            except psutil.NoSuchProcess:
                pass
        lancado.wait(timeout=10)
        lancado.stdout.close()


# --- dev.ps1 e clean-dev.ps1 ------------------------------------------------

# A tabela no lugar do WMI, e o anotador no lugar do Stop-Process.
_MAQUINA_DE_MENTIRA = """
$ErrorActionPreference = 'Stop'
$tabela = @(Get-Content -Raw -Encoding UTF8 '{tabela}' | ConvertFrom-Json | ForEach-Object {{ $_ }})
$global:encerrados = @()
function Stop-Process {{ param($Id, [switch]$Force, $ErrorAction) $global:encerrados += [int]$Id }}
function Start-Sleep {{ param($Milliseconds) }}
function chcp {{ }}
function Get-NetTCPConnection {{
    param($LocalPort, $State, $ErrorAction)
    if ($LocalPort -eq {porta}) {{ [pscustomobject]@{{ OwningProcess = {dono} }} }}
}}
function Get-CimInstance {{
    param($ClassName, $Filter, $ErrorAction)
    if ($Filter -match '^ParentProcessId\\s*=\\s*(\\d+)$') {{
        $numero = [int]$Matches[1]; return $tabela | Where-Object {{ $_.ParentProcessId -eq $numero }}
    }}
    if ($Filter -match '^ProcessId\\s*=\\s*(\\d+)$') {{
        $numero = [int]$Matches[1]; return $tabela | Where-Object {{ $_.ProcessId -eq $numero }}
    }}
    $nomes = @([regex]::Matches($Filter, "Name = '([^']+)'") | ForEach-Object {{ $_.Groups[1].Value }})
    if (-not $nomes) {{ throw "filtro inesperado: $Filter" }}
    $tabela | Where-Object {{ $nomes -contains $_.Name }}
}}
"""

# Do dev.ps1, só o que limpa: rodá-lo inteiro subiria o app.
_LIMPEZA_DO_DEV = """
$BASE = '{base}'
$projectPorts = @({porta})
$ast = [System.Management.Automation.Language.Parser]::ParseFile("$BASE/dev.ps1", [ref]$null, [ref]$null)
$ast.FindAll({{
    param($n)
    $n -is [System.Management.Automation.Language.CommandAst] -and
        $n.InvocationOperator -eq 'Dot' -and $n.Extent.Text -match 'bin'
}}, $false) | ForEach-Object {{ . ([scriptblock]::Create($_.Extent.Text)) }}
$ast.FindAll({{
    param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst]
}}, $true) | Where-Object {{
    $_.Name -in 'Stop-ProcessTree', 'Test-CortadorProcess', 'Clear-DevEnvironment', 'Get-PortasOcupadasAlheias'
}} | ForEach-Object {{ . ([scriptblock]::Create($_.Extent.Text)) }}
"""

_LIMPEZAS = {
    "dev.ps1": _LIMPEZA_DO_DEV + "Clear-DevEnvironment\n",
    "clean-dev.ps1": ". '{base}/clean-dev.ps1'\n",
}


def _rodar_powershell(checkouts, tmp_path: Path, corpo: str, dono: int = 0):
    """Roda o corpo com os scripts copiados para a principal de mentira."""
    base = checkouts.principal
    (base / "bin").mkdir(exist_ok=True)
    for script in [*RAIZ.glob("*dev.ps1"), *(RAIZ / "bin").glob("*.ps1")]:
        shutil.copy(script, base / script.relative_to(RAIZ))
    tabela = tmp_path / "tabela.json"
    linhas = [
        {**p, "ExecutablePath": "", "CreationDate": p["Nascimento"]} for p in _processos(checkouts)
    ]
    tabela.write_text(json.dumps(linhas), encoding="utf-8")
    lancador = tmp_path / "lancador.ps1"
    texto = (_MAQUINA_DE_MENTIRA + corpo).format(tabela=tabela, base=base, porta=48111, dono=dono)
    lancador.write_text(texto, encoding="utf-8-sig")
    resultado = subprocess.run(
        [POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(lancador)],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    assert resultado.returncode == 0, resultado.stderr
    return json.loads(resultado.stdout.rsplit("RESPOSTA=", 1)[1])


@precisa_de_powershell
@pytest.mark.integration  # sobe o PowerShell de verdade
@pytest.mark.parametrize("script", list(_LIMPEZAS))
def test_varredura_dos_scripts_poupa_o_render_do_worktree(script, checkouts, tmp_path):
    corpo = _LIMPEZAS[script] + (
        "[Console]::Out.Write('RESPOSTA=' + (ConvertTo-Json -InputObject @($global:encerrados) -Compress))"
    )
    assert set(_rodar_powershell(checkouts, tmp_path, corpo)) == A_ENCERRAR


@precisa_de_powershell
@pytest.mark.integration  # sobe o PowerShell de verdade
@pytest.mark.parametrize("dono,acusada", [(22, True), (12, False)])
def test_porta_de_processo_poupado_e_acusada(dono, acusada, checkouts, tmp_path):
    """O start espera o processo NOSSO morrer; o poupado vai ficar, e tem de aparecer."""
    corpo = _LIMPEZA_DO_DEV + (
        "$portas = @(Get-PortasOcupadasAlheias | ForEach-Object { $_.Pid })\n"
        "[Console]::Out.Write('RESPOSTA=' + (ConvertTo-Json -InputObject $portas -Compress))"
    ).replace("{", "{{").replace("}", "}}")
    assert _rodar_powershell(checkouts, tmp_path, corpo, dono) == ([dono] if acusada else [])


# --- quais são os worktrees -------------------------------------------------


def _normalizados(caminhos) -> set[str]:
    return {servidores.normalizar(str(caminho)) for caminho in caminhos}


def test_worktrees_registrados_pelo_git(checkouts):
    esperado = _normalizados([checkouts.irmao, checkouts.aninhado])
    assert _normalizados(servidores.worktrees_do_checkout(checkouts.principal)) == esperado


def test_worktrees_de_quem_nao_e_a_arvore_principal_sao_nenhum(checkouts, tmp_path):
    # Num worktree o `.git` é um arquivo: nenhuma junção aponta para ele.
    assert servidores.worktrees_do_checkout(checkouts.irmao) == []
    assert servidores.worktrees_do_checkout(tmp_path / "sem-git") == []


@precisa_de_powershell
@pytest.mark.integration  # sobe o PowerShell de verdade
def test_worktrees_iguais_no_powershell(checkouts, tmp_path):
    # Colchete é curinga no PowerShell; e o git pode gravar o caminho relativo.
    com_colchete = tmp_path / "ger[x]cortes"
    registro = com_colchete / ".git" / "worktrees" / "d-2"
    registro.mkdir(parents=True)
    (registro / "gitdir").write_text("../../../../d-2/.git\n", encoding="utf-8")
    corpo = (
        ". '{base}/bin/dono-do-processo.ps1'\n"
        f"$bases = @('{{base}}', '{checkouts.irmao}', '{com_colchete}')\n"
        "$achados = @(foreach ($b in $bases) {{ ,@(Get-WorktreesDoCheckout -Base $b) }})\n"
        "[Console]::Out.Write('RESPOSTA=' + (ConvertTo-Json -InputObject $achados -Compress -Depth 3))"
    )
    da_principal, do_irmao, do_colchete = _rodar_powershell(checkouts, tmp_path, corpo)
    assert _normalizados(da_principal) == _normalizados([checkouts.irmao, checkouts.aninhado])
    assert do_irmao == []
    assert _normalizados(do_colchete) == _normalizados([tmp_path / "d-2"])
    assert _normalizados(servidores.worktrees_do_checkout(com_colchete)) == _normalizados(
        do_colchete
    )
