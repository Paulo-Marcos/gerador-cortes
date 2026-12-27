"""Encerrar uma árvore poupa o órfão alheio que só parece ser dela.

O Windows não troca o PID do pai anotado num processo quando o pai morre, e
reaproveita os PIDs. Um órfão antigo passa então a "ser filho" de quem recebeu o
número do pai dele. A PROD vive assim: o `iniciar-app.ps1` lança o `dev.ps1` e
sai. Parar o DEV podia encerrá-la, se um processo do DEV tivesse aquele número.

O critério: um filho nunca nasce antes do próprio pai, e isso vale em cada nível
da árvore, não só contra a raiz.

Aqui os processos são de verdade, todos criados pelo teste, e o encerramento
também. Só o PID do pai do órfão é trocado na leitura, porque não dá para pedir
ao Windows que reaproveite um número.

Pedido → teste:
- o órfão mais velho que o "pai" é poupado, e a árvore legítima, de três níveis,
  é encerrada inteira → `test_python_*` e `test_script_*`;
- a data de nascimento que não se consegue ler poupa → `test_script_sem_data_*`;
- processo que já saiu não é encerrado pelo número → `test_morto_na_espera_*`.
"""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import psutil
import pytest
from app.core import process_runner

RAIZ = Path(__file__).resolve().parents[2]
# (script, função que encerra a árvore)
SCRIPTS = [
    ("dev.ps1", "Stop-ProcessTree"),
    ("clean-dev.ps1", "Stop-ProcessTree"),
    ("iniciar-app.ps1", "Stop-ArvoreDeProcessos"),
]
POWERSHELL = shutil.which("powershell") or shutil.which("pwsh")
# O python do venv no Windows é um lançador que sobe outro: mais um nível à toa.
PY = getattr(sys, "_base_executable", None) or sys.executable

_spec = importlib.util.spec_from_file_location("servidores", RAIZ / "bin" / "servidores.py")
servidores = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(servidores)

precisa_de_powershell = pytest.mark.skipif(
    POWERSHELL is None, reason="precisa do PowerShell (powershell ou pwsh) no PATH"
)
pytestmark = pytest.mark.integration  # sobe processos de verdade

_DORME = "import time; time.sleep(120)"
# Só lança o filho quando o teste manda: o órfão tem de nascer antes dele.
_RAIZ = """
import os, pathlib, subprocess, sys, time
pasta = pathlib.Path(sys.argv[1])
(pasta / "raiz_pronta").touch()
while not (pasta / "pode_lancar").exists():
    time.sleep(0.02)
subprocess.Popen([sys.executable, "-c", sys.argv[2], str(pasta), sys.argv[3]])
time.sleep(120)
"""
_FILHO = """
import os, pathlib, subprocess, sys, time
neto = subprocess.Popen([sys.executable, "-c", sys.argv[2]])
rascunho = pathlib.Path(sys.argv[1]) / "pids.tmp"
rascunho.write_text(f"{os.getpid()} {neto.pid}")
rascunho.replace(rascunho.with_name("pids"))
time.sleep(120)
"""


def _esperar(condicao, o_que: str, limite_s: float = 30.0) -> None:
    fim = time.monotonic() + limite_s
    while not condicao():
        assert time.monotonic() < fim, o_que
        time.sleep(0.02)


def _vivo(processo: psutil.Process) -> bool:
    try:
        return processo.is_running() and processo.status() != psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return False


@pytest.fixture
def maquina(tmp_path):
    """raiz → filho → neto, e um órfão alheio nascido entre a raiz e o filho."""
    lancados = [subprocess.Popen([PY, "-c", _RAIZ, str(tmp_path), _FILHO, _DORME])]
    processos = [psutil.Process(lancados[0].pid)]
    try:
        _esperar((tmp_path / "raiz_pronta").exists, "a raiz não subiu")
        time.sleep(0.1)  # o relógio de nascimento do Linux anda de 10 em 10 ms
        lancados.append(subprocess.Popen([PY, "-c", _DORME]))
        orfao = psutil.Process(lancados[1].pid)
        processos.append(orfao)
        time.sleep(0.1)
        (tmp_path / "pode_lancar").touch()
        _esperar((tmp_path / "pids").exists, "o filho não subiu")
        filho, neto = (psutil.Process(int(p)) for p in (tmp_path / "pids").read_text().split())
        processos += [filho, neto]
        raiz = processos[0]
        assert raiz.create_time() < orfao.create_time() < filho.create_time()
        yield SimpleNamespace(raiz=raiz, filho=filho, neto=neto, orfao=orfao)
    finally:
        for processo in processos:
            if _vivo(processo):
                processo.kill()
        for lancado in lancados:
            lancado.wait(timeout=10)


def _conferir(maquina) -> None:
    for nome in ("raiz", "filho", "neto"):
        processo = getattr(maquina, nome)
        _esperar(lambda p=processo: not _vivo(p), f"{nome} sobreviveu ao encerramento", 10)
    assert _vivo(maquina.orfao), "encerrou um processo que não é da árvore"


# --- os dois encerramentos em Python -----------------------------------------


@pytest.mark.parametrize("quem", ["servidores", "process_runner"])
def test_python_encerra_a_arvore_e_poupa_o_orfao(quem, maquina, monkeypatch):
    mapa = psutil._ppid_map
    monkeypatch.setattr(
        psutil, "_ppid_map", lambda: mapa() | {maquina.orfao.pid: maquina.filho.pid}
    )

    if quem == "servidores":
        servidores.encerrar_arvore(maquina.raiz)
    else:
        process_runner.encerrar_arvore(maquina.raiz.pid)

    _conferir(maquina)


@pytest.mark.parametrize("modulo", [servidores, process_runner], ids=["servidores", "runner"])
def test_morto_na_espera_nao_e_encerrado_pelo_numero(modulo, monkeypatch):
    """O psutil deixa de conferir o PID de quem ele já viu morto: encerrá-lo
    atingiria quem recebesse o número depois."""
    encerrados = []

    def processo(nome: str, vivo: bool):
        anotar = lambda: encerrados.append(nome)  # noqa: E731
        return SimpleNamespace(pid=0, is_running=lambda: vivo, terminate=anotar, kill=anotar)

    raiz, morto = processo("raiz", True), processo("morto", False)
    monkeypatch.setattr(modulo, "_descendentes", lambda _p: [morto])
    monkeypatch.setattr(psutil, "Process", lambda _pid: raiz)
    monkeypatch.setattr(psutil, "wait_procs", lambda _todos, timeout: ([], [morto]))

    modulo.encerrar_arvore(raiz if modulo is servidores else 0)

    assert encerrados == ["raiz"]


# --- o encerramento dos scripts de start ---------------------------------------

# O `Stop-Process` é o de verdade. A leitura também, no Windows; fora dele não há
# WMI, e a tabela vem do psutil. Nos dois, só o pai do órfão é trocado.
_LEITURA = """
$ErrorActionPreference = 'Stop'
$orfao = {orfao}; $paiReaproveitado = {filho}; $semData = {sem_data}
$tabela = @(Get-Content -Raw -Encoding UTF8 '{tabela}' | ConvertFrom-Json | ForEach-Object {{ $_ }})
function Get-CimInstance {{
    param($ClassName, $Filter, $ErrorAction)
    if ($tabela.Count) {{ $todos = $tabela }} else {{
        $todos = @(CimCmdlets\\Get-CimInstance $ClassName |
            Select-Object ProcessId, ParentProcessId, CreationDate, Name, CommandLine, ExecutablePath)
    }}
    foreach ($p in $todos) {{
        if ($p.ProcessId -eq $orfao) {{ $p.ParentProcessId = $paiReaproveitado }}
        if ($p.ProcessId -eq $semData) {{ $p.CreationDate = $null }}
    }}
    if ($Filter -notmatch '^(ParentProcessId|ProcessId)\\s*=\\s*(\\d+)$') {{ throw "filtro inesperado: $Filter" }}
    $campo = $Matches[1]; $numero = [int]$Matches[2]
    $todos | Where-Object {{ $_.$campo -eq $numero }}
}}
$BASE = '{raiz_do_repo}'
$ast = [System.Management.Automation.Language.Parser]::ParseFile("$BASE/{script}", [ref]$null, [ref]$null)
$ast.FindAll({{
    param($n)
    $n -is [System.Management.Automation.Language.CommandAst] -and
        $n.InvocationOperator -eq 'Dot' -and $n.Extent.Text -match 'dono-do-processo'
}}, $false) | ForEach-Object {{ . ([scriptblock]::Create($_.Extent.Text.Replace('$PSScriptRoot', '$BASE'))) }}
$ast.FindAll({{
    param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst]
}}, $true) | Where-Object {{ $_.Name -eq '{funcao}' }} |
    ForEach-Object {{ . ([scriptblock]::Create($_.Extent.Text)) }}
$opcoes = @{{ ProcessId = {raiz} }}
if ((Get-Command {funcao}).Parameters.ContainsKey('IncludeRoot')) {{ $opcoes.IncludeRoot = $true }}
{funcao} @opcoes
"""


def _tabela_do_psutil() -> list[dict]:
    if os.name == "nt":
        return []
    tabela = []
    for p in psutil.process_iter(["ppid", "create_time", "name"]):
        i = p.info
        linha = {"ProcessId": p.pid, "ParentProcessId": i["ppid"], "Name": i["name"]}
        tabela.append(linha | {"CreationDate": i["create_time"]})
    return tabela


def _parar_pelo_script(alvo: tuple, maquina, tmp_path: Path, sem_data: int = -1) -> None:
    script, funcao = alvo
    tabela = tmp_path / "tabela.json"
    tabela.write_text(json.dumps(_tabela_do_psutil()), encoding="utf-8")
    lancador = tmp_path / "lancador.ps1"
    lancador.write_text(
        _LEITURA.format(
            orfao=maquina.orfao.pid,
            filho=maquina.filho.pid,
            raiz=maquina.raiz.pid,
            sem_data=sem_data,
            tabela=tabela,
            raiz_do_repo=RAIZ,
            script=script,
            funcao=funcao,
        ),
        encoding="utf-8-sig",
    )
    resultado = subprocess.run(
        [POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(lancador)],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=90,
    )
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr


por_script = pytest.mark.parametrize("alvo", SCRIPTS, ids=[script for script, _ in SCRIPTS])


@precisa_de_powershell
@por_script
def test_script_encerra_a_arvore_e_poupa_o_orfao(alvo, maquina, tmp_path):
    _parar_pelo_script(alvo, maquina, tmp_path)
    _conferir(maquina)


@precisa_de_powershell
@por_script
def test_script_sem_data_do_filho_poupa(alvo, maquina, tmp_path):
    """Sem a data não há como provar que o neto é da árvore: na dúvida, ele fica."""
    _parar_pelo_script(alvo, maquina, tmp_path, sem_data=maquina.neto.pid)
    _esperar(lambda: not _vivo(maquina.filho), "o filho sobreviveu", 10)
    assert _vivo(maquina.neto)
    assert _vivo(maquina.orfao)


@precisa_de_powershell
@por_script
def test_script_sem_data_do_pai_poupa(alvo, maquina, tmp_path):
    """No PowerShell, `data -ge $null` é verdadeiro: sem a data do pai, todo mundo
    passaria por filho."""
    _parar_pelo_script(alvo, maquina, tmp_path, sem_data=maquina.raiz.pid)
    _esperar(lambda: not _vivo(maquina.raiz), "a raiz sobreviveu", 10)
    assert _vivo(maquina.filho)
    assert _vivo(maquina.orfao)
