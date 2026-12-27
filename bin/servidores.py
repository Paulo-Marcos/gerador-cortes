"""Servidor que um checkout sobe, o mesmo checkout derruba (D-1304).

## O problema

Um agente num worktree sobe o Vite para conferir a tela, a sessão termina e o
processo fica: já sobrou um em `C:\\DEV\\gerador-cortes-worktrees\\<id>` na
porta 4391, segurando 1,2 GB numa máquina de 16 GB. Ninguém sabia o PID, e
encerrar "todo node" derrubaria a PROD e apps de terceiros.

## O que este script faz

- `subir`: lança o servidor desacoplado do terminal e REGISTRA o PID em
  `.guia/servidores/<pid>.json`; o log vai ao lado, `<nome>-<data>.log`, e o
  caminho fica na entrada. O `dev.ps1` e o `studio.ps1` gravam no mesmo registro.
- `parar`: encerra, pela árvore, cada PID registrado. Com `--varrer`, também
  qualquer processo cuja LINHA DE COMANDO cite este checkout (é o `stop-dev`).
  No fim, lista as portas que ainda escutam por um processo deste checkout:
  saída 0 só quando não sobrou nenhuma.
- `listar`: o que está registrado e se ainda vive.

## Como ele não encerra o que não é dele

- Do registro, só o PID cujo instante de criação bate com o gravado: o Windows
  reaproveita PID, e o número sozinho pode apontar para outro programa.
- Na varredura, só `python`, `node` e `ffmpeg` com o caminho do checkout na
  linha de comando — nunca por nome sozinho — e o `powershell -File` do
  `dev.ps1`/`studio.ps1` deste checkout. O caminho casa até a FRONTEIRA da
  pasta: `C:\\DEV\\gerador-cortes` não casa `C:\\DEV\\gerador-cortes-worktrees\\x`,
  nem o worktree de sessão aninhado em `.claude\\worktrees\\`.
- O caminho de pasta compartilhada (`node_modules`, `.venv`) não basta: o worktree
  as usa por junção, e o ffmpeg que o Remotion lança num render de lá aparece com
  o caminho da árvore principal. Ali quem decide é quem o lançou (D-1306).
- Nunca o próprio processo nem quem o chamou (o terminal do agente).

Uso (de dentro do checkout, pelo `backend/.venv`, que tem o psutil):
    python bin/servidores.py subir --nome vite --porta 4391 -- npm run dev -- --port 4391
    python bin/servidores.py parar --varrer
    python bin/servidores.py listar
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path

try:
    import psutil
except ImportError:  # pragma: no cover — depende do Python que roda o script
    sys.stderr.write(
        "Falta o psutil. Rode pelo backend/.venv (bin\\bootstrap.ps1 -Dev o instala).\n"
    )
    raise SystemExit(2) from None

CHECKOUT = Path(__file__).resolve().parents[1]
PASTA_DO_REGISTRO = CHECKOUT / ".guia" / "servidores"

# Diferença tolerada entre o instante gravado e o do processo: o PowerShell e o
# psutil leem o mesmo relógio do Windows, mas arredondam diferente.
_TOLERANCIA_DE_CRIACAO_S = 2.0
_ESPERA_DO_TERMINATE_S = 5.0
_ESPERA_PADRAO_DA_PORTA_S = 60.0
_INTERVALO_DA_SONDA_S = 0.25
_TEMPO_DA_SONDA_S = 0.5

_PROGRAMAS_DO_PROJETO = ("python", "node", "ffmpeg", "ffprobe")
_SHELLS = ("powershell", "pwsh")
_SUPERVISORES = ("dev.ps1", "studio.ps1")
# Onde o app do Claude põe os worktrees das sessões, dentro do checkout principal.
_WORKTREES_ANINHADOS = "/.claude/worktrees/"
# Só leem e gravam arquivos: citar uma mídia do checkout não diz quem os lançou.
_FERRAMENTAS = ("ffmpeg", "ffprobe")


# --- quem é deste checkout --------------------------------------------------


def normalizar(texto: str) -> str:
    """Caminho comparável: minúsculo, barra normal, sem barra no fim."""
    return texto.replace("\\", "/").lower().rstrip("/")


def pertence_ao_checkout(linha_de_comando: str, checkout: Path | str) -> bool:
    """Se a linha de comando cita o checkout até a fronteira da pasta.

    O caminho que segue para `.claude/worktrees/` não conta: ali o app do Claude
    cria os worktrees das sessões, DENTRO da árvore principal, e cada um é
    outro checkout — o `stop-dev` da árvore principal derrubava os servidores
    deles.
    """
    pasta = re.escape(normalizar(str(checkout)))
    aninhado = re.escape(_WORKTREES_ANINHADOS)
    padrao = pasta + rf"(?!{aninhado})(?=[/\"'\s]|$)"
    return re.search(padrao, normalizar(linha_de_comando)) is not None


def worktrees_do_checkout(checkout: Path) -> list[Path]:
    """Os outros worktrees, quando este checkout é a árvore principal (D-1306).

    Lê o registro do git, `.git/worktrees/<nome>/gitdir`, que guarda o caminho do
    `.git` de cada um. Num worktree o `.git` é um arquivo, e a lista sai vazia:
    as junções apontam sempre para a principal, nunca para ele.
    """
    achados = []
    for registro in sorted((checkout / ".git" / "worktrees").glob("*/gitdir")):
        try:
            alvo = registro.read_text(encoding="utf-8").strip()
        except OSError:
            continue
        # O git grava absoluto ou relativo a esta pasta (`worktree.useRelativePaths`).
        achados.append(Path(os.path.normpath(registro.parent / alvo)).parent)
    return achados


def prova_que_e_do_checkout(nome: str, linha_de_comando: str, checkout: Path | str) -> bool:
    """Se a linha cita o checkout fora das pastas que os worktrees usam por junção."""
    if _programa(nome).startswith(_FERRAMENTAS):
        return False
    pasta = re.escape(normalizar(str(checkout)))
    aninhado = re.escape(_WORKTREES_ANINHADOS)
    fronteira = r"(?=[/\"'\s]|$)"
    por_juncao = r"/[^\"'\s]*(?:node_modules|\.venv)" + fronteira
    padrao = pasta + rf"(?!{aninhado})(?!{por_juncao}){fronteira}"
    return re.search(padrao, normalizar(linha_de_comando)) is not None


def lancado_por_worktree(
    linhagem: Iterable[tuple[str, str]], checkout: Path | str, worktrees: list[Path]
) -> bool:
    """Se o processo é de um worktree, embora cite este checkout (D-1306).

    `linhagem` são os (nome, linha de comando) do processo e dos pais vivos, do
    mais próximo ao mais distante. Decide o primeiro que se identifica; se
    ninguém se identifica (o órfão), vale o caminho, e ele é deste checkout.
    """
    for nome, linha in linhagem:
        if any(pertence_ao_checkout(linha, worktree) for worktree in worktrees):
            return True
        if prova_que_e_do_checkout(nome, linha, checkout):
            return False
    return False


def e_supervisor(linha_de_comando: str, checkout: Path | str) -> bool:
    """`powershell -File <checkout>/dev.ps1` (ou studio.ps1) — não quem só cita o arquivo."""
    pasta = re.escape(normalizar(str(checkout)))
    scripts = "|".join(re.escape(s) for s in _SUPERVISORES)
    padrao = r"-file\s+[\"']?" + pasta + r"/(" + scripts + r")[\"']?(\s|$)"
    return re.search(padrao, normalizar(linha_de_comando)) is not None


def _programa(nome: str) -> str:
    return normalizar(Path(nome or "").stem)


def alvo_da_varredura(nome: str, linha_de_comando: str, checkout: Path | str) -> bool:
    """Processo que o `stop-dev` encerra: programa do projeto com o caminho, ou o supervisor."""
    programa = _programa(nome)
    if programa.startswith(_PROGRAMAS_DO_PROJETO):
        return pertence_ao_checkout(linha_de_comando, checkout)
    if programa in _SHELLS:
        return e_supervisor(linha_de_comando, checkout)
    return False


# --- o registro -------------------------------------------------------------


def registrar(
    processo: psutil.Process,
    nome: str,
    porta: int | None,
    comando: str,
    pasta: Path,
    log: Path | None = None,
) -> Path:
    """Grava a entrada do servidor; devolve o arquivo."""
    pasta.mkdir(parents=True, exist_ok=True)
    entrada = {
        "pid": processo.pid,
        "criado": processo.create_time(),
        "nome": nome,
        "porta": porta,
        "comando": comando,
        "inicio": datetime.now().isoformat(timespec="seconds"),
        "log": str(log) if log else None,
    }
    arquivo = pasta / f"{processo.pid}.json"
    arquivo.write_text(json.dumps(entrada, ensure_ascii=False, indent=2), encoding="utf-8")
    return arquivo


def ler_registro(pasta: Path) -> list[tuple[Path, dict]]:
    """As entradas legíveis. `utf-8-sig`: o PowerShell 5.1 grava com BOM."""
    entradas = []
    for arquivo in sorted(pasta.glob("*.json")) if pasta.is_dir() else []:
        try:
            dados = json.loads(arquivo.read_text(encoding="utf-8-sig"))
            int(dados["pid"])
        except (OSError, ValueError, KeyError, TypeError):
            continue
        entradas.append((arquivo, dados))
    return entradas


def mesmo_processo(entrada: dict, processo: psutil.Process) -> bool:
    """Se o PID registrado ainda é o processo que foi registrado."""
    criado = entrada.get("criado")
    if criado is None:
        return False
    try:
        return abs(processo.create_time() - float(criado)) <= _TOLERANCIA_DE_CRIACAO_S
    except (psutil.Error, ValueError, TypeError):
        return False


# --- encerrar ---------------------------------------------------------------


def _descendentes(processo: psutil.Process) -> list[psutil.Process]:
    """Filhos, netos e adiante, cada um conferido contra o pai IMEDIATO.

    O Windows mantém anotado o PID do pai que já morreu, e reaproveita PIDs: um
    órfão alheio (a PROD, que sobrevive a quem a lançou) pode parecer filho de quem
    recebeu o número. Filho não nasce antes do pai, e o `children` do psutil confere
    isso; mas com `recursive=True` ele só compara com a raiz, e o órfão passa.
    Mesmo critério do `app/core/process_runner.py` e do `bin/dono-do-processo.ps1`.
    """
    try:
        filhos = processo.children()
    except psutil.NoSuchProcess:
        return []
    return [p for filho in filhos for p in (*_descendentes(filho), filho)]


def encerrar_arvore(processo: psutil.Process) -> list[int]:
    """Encerra o processo e todos os descendentes; devolve os PIDs atingidos."""
    if not processo.is_running():
        return []
    arvore = [*_descendentes(processo), processo]
    for p in arvore:
        try:
            # O psutil não confere mais o PID de quem ele já viu morto.
            if p.is_running():
                p.terminate()
        except psutil.Error:
            pass
    _, vivos = psutil.wait_procs(arvore, timeout=_ESPERA_DO_TERMINATE_S)
    for p in vivos:
        try:
            if p.is_running():
                p.kill()
        except psutil.Error:
            pass
    psutil.wait_procs(vivos, timeout=_ESPERA_DO_TERMINATE_S)
    return [p.pid for p in arvore]


def protegidos() -> set[int]:
    """Este processo e toda a linha de quem o chamou."""
    eu = psutil.Process()
    return {eu.pid, *(p.pid for p in eu.parents())}


def _linha(processo: psutil.Process) -> str:
    try:
        return " ".join(processo.cmdline())
    except psutil.Error:
        return ""


def linhagem(processo: psutil.Process) -> Iterable[tuple[str, str]]:
    """(nome, linha de comando) do processo e dos pais vivos, um a um."""
    try:
        familia = [processo, *processo.parents()]
    except psutil.Error:
        familia = [processo]
    for membro in familia:
        try:
            nome = membro.name()
        except psutil.Error:
            nome = ""
        yield nome, _linha(membro)


def parar_registrados(pasta: Path) -> list[str]:
    """Encerra cada servidor do registro e apaga a entrada. Devolve o relato."""
    poupar = protegidos()
    relato = []
    for arquivo, entrada in ler_registro(pasta):
        pid, nome = int(entrada["pid"]), entrada.get("nome", "?")
        try:
            processo = psutil.Process(pid)
        except psutil.NoSuchProcess:
            relato.append(f"{nome} (PID {pid}) já tinha saído.")
        else:
            if pid in poupar:
                continue
            if mesmo_processo(entrada, processo):
                encerrar_arvore(processo)
                relato.append(f"{nome} (PID {pid}) encerrado.")
            else:
                relato.append(f"{nome}: o PID {pid} é hoje outro programa; não foi tocado.")
        arquivo.unlink(missing_ok=True)
    return relato


def varrer(checkout: Path, processos: Iterable[psutil.Process] | None = None) -> list[str]:
    """Encerra o que sobrou deste checkout pela linha de comando."""
    poupar = protegidos()
    worktrees = worktrees_do_checkout(checkout)
    relato = []
    for processo in processos if processos is not None else psutil.process_iter(["name"]):
        if processo.pid in poupar:
            continue
        try:
            nome = processo.name()
        except psutil.Error:
            continue
        linha = _linha(processo)
        if not linha or not alvo_da_varredura(nome, linha, checkout):
            continue
        if not lancado_por_worktree(linhagem(processo), checkout, worktrees):
            encerrar_arvore(processo)
            relato.append(f"{nome} (PID {processo.pid}) encerrado: {linha[:120]}")
    return relato


def portas_do_checkout(checkout: Path) -> list[tuple[int, int, str]]:
    """Portas em LISTEN cujo dono cita este checkout: (porta, pid, linha)."""
    try:
        conexoes = psutil.net_connections(kind="inet")
    except psutil.Error:
        return []
    worktrees = worktrees_do_checkout(checkout)
    achadas = set()
    for conexao in conexoes:
        if conexao.status != psutil.CONN_LISTEN or not conexao.pid:
            continue
        try:
            processo = psutil.Process(conexao.pid)
        except psutil.NoSuchProcess:
            continue
        linha = _linha(processo)
        if not pertence_ao_checkout(linha, checkout):
            continue
        if not lancado_por_worktree(linhagem(processo), checkout, worktrees):
            achadas.add((conexao.laddr.port, conexao.pid, linha))
    return sorted(achadas)


def escutando(porta: int) -> bool:
    """Se alguém aceita conexão na porta, por IPv4 ou IPv6 (o `localhost`)."""
    for familia, host in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        try:
            with socket.socket(familia, socket.SOCK_STREAM) as s:
                s.settimeout(_TEMPO_DA_SONDA_S)
                if s.connect_ex((host, porta)) == 0:
                    return True
        except OSError:
            continue
    return False


def parar(checkout: Path, pasta: Path, com_varredura: bool) -> int:
    """O `stop-dev`: registro, varredura opcional e a prova das portas."""
    relato = parar_registrados(pasta)
    if com_varredura:
        relato += varrer(checkout)
    for linha in relato or ["Nenhum processo deste checkout estava rodando."]:
        sys.stdout.write(f"  {linha}\n")
    sobras = portas_do_checkout(checkout)
    for porta, pid, linha in sobras:
        sys.stdout.write(f"  AINDA ESCUTA: porta {porta}, PID {pid}: {linha[:120]}\n")
    if not sobras:
        sys.stdout.write("  Nenhuma porta deste checkout ficou escutando.\n")
    return 1 if sobras else 0


# --- subir ------------------------------------------------------------------


def _opcoes_de_desacoplar() -> dict:
    """O servidor sobrevive ao terminal que o lançou — por isso o registro."""
    if os.name == "nt":
        grupo = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        sem_janela = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        return {"creationflags": grupo | sem_janela}
    return {"start_new_session": True}


def subir(nome: str, porta: int | None, comando: list[str], pasta: Path, espera_s: float) -> int:
    if porta is not None and escutando(porta):
        sys.stderr.write(f"A porta {porta} já está em uso; nada foi lançado.\n")
        return 1
    # `npm` no Windows é `npm.cmd`: sem shell, só o caminho resolvido o acha.
    executavel = shutil.which(comando[0]) or comando[0]
    pasta.mkdir(parents=True, exist_ok=True)
    # O nome do log se decide ANTES de lançar: o PID ainda não existe, e no
    # Windows um arquivo aberto pelo filho não pode ser renomeado depois
    # (WinError 32). Quem procura o log acha o caminho no registro.
    seguro = re.sub(r"[^\w.-]", "_", nome)
    arquivo_de_log = pasta / f"{seguro}-{datetime.now():%Y%m%d-%H%M%S}-{os.getpid()}.log"
    with arquivo_de_log.open("wb") as log:
        filho = subprocess.Popen(
            [executavel, *comando[1:]],
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            **_opcoes_de_desacoplar(),
        )
    registrar(psutil.Process(filho.pid), nome, porta, " ".join(comando), pasta, arquivo_de_log)
    sys.stdout.write(f"{nome} subiu: PID {filho.pid}, log em {arquivo_de_log}\n")
    if porta is None:
        return 0
    limite = time.monotonic() + espera_s
    while time.monotonic() < limite:
        if escutando(porta):
            sys.stdout.write(f"{nome} escutando em http://localhost:{porta}\n")
            return 0
        if filho.poll() is not None:
            sys.stderr.write(f"{nome} saiu com código {filho.returncode}; veja {arquivo_de_log}\n")
            return 1
        time.sleep(_INTERVALO_DA_SONDA_S)
    sys.stderr.write(f"{nome} não abriu a porta {porta} em {espera_s:.0f}s (segue registrado).\n")
    return 1


def listar(pasta: Path) -> int:
    entradas = ler_registro(pasta)
    if not entradas:
        sys.stdout.write("Nenhum servidor registrado.\n")
    for _, entrada in entradas:
        pid = int(entrada["pid"])
        try:
            vivo = mesmo_processo(entrada, psutil.Process(pid))
        except psutil.NoSuchProcess:
            vivo = False
        porta = entrada.get("porta") or "-"
        estado = "rodando" if vivo else "parado"
        sys.stdout.write(f"{entrada.get('nome', '?')}\tPID {pid}\tporta {porta}\t{estado}\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="acao", required=True)
    p_subir = sub.add_parser("subir", help="lança e registra um servidor")
    p_subir.add_argument("--nome", required=True)
    p_subir.add_argument("--porta", type=int)
    p_subir.add_argument("--esperar", type=float, default=_ESPERA_PADRAO_DA_PORTA_S)
    p_subir.add_argument("comando", nargs=argparse.REMAINDER)
    p_parar = sub.add_parser("parar", help="encerra o registrado (e o resto, com --varrer)")
    p_parar.add_argument("--varrer", action="store_true")
    sub.add_parser("listar", help="mostra o registro")
    args = parser.parse_args(argv)

    if args.acao == "subir":
        comando = args.comando[1:] if args.comando[:1] == ["--"] else args.comando
        if not comando:
            parser.error("falta o comando depois de --")
        return subir(args.nome, args.porta, comando, PASTA_DO_REGISTRO, args.esperar)
    if args.acao == "parar":
        return parar(CHECKOUT, PASTA_DO_REGISTRO, args.varrer)
    return listar(PASTA_DO_REGISTRO)


if __name__ == "__main__":
    sys.exit(main())
