"""Uma issue por GHSA alto ou crítico do npm audit na main (D-1265).

Desde a D-1265 o alerta numa dependência que o PR não tocou só avisa no CI: não
congela a fila. Para não virar esquecimento, o job agendado `npm-audit-alerta.yml`
roda o portão na main e este script abre uma issue por GHSA novo (o pedido de
hotfix) e fecha a issue do GHSA que sumiu do relatório.

Uso: python3 bin/npm_audit_issues.py frontend=<barram.json> video-renderer=<barram.json>
(os arquivos vêm de `npm_audit_gate.py --json-barram`).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys

PREFIXO = "npm audit: "
AUTOR_DO_JOB = "app/github-actions"


def titulo(alerta: dict) -> str:
    return f"{PREFIXO}{alerta['ghsa']} ({alerta['pacote']}, {alerta['severidade']})"


def ghsa_do_titulo(texto: str) -> str | None:
    if not texto.startswith(PREFIXO):
        return None
    return texto.removeprefix(PREFIXO).split(" ", 1)[0] or None


def corpo(alerta: dict, pastas: list[str], execucao: str) -> str:
    return "\n".join(
        [
            f"Alerta **{alerta['severidade']}** do npm audit na `main`: {alerta['titulo']}",
            "",
            f"- Aviso: https://github.com/advisories/{alerta['ghsa']}",
            f"- Pacote: `{alerta['pacote']}`, em {', '.join(f'`{p}/`' for p in pastas)}",
            f"- Execução: {execucao}",
            "",
            "Pede hotfix: subir a dependência (versão corrigida ou `overrides`) num PR"
            " com prioridade `hotfix` na fila. Sem versão corrigida, uma exceção datada"
            " em `bin/npm_audit_gate.py` (D-872).",
            "",
            "Esta issue fecha sozinha quando o alerta sumir do relatório (D-1265).",
        ]
    )


def planejar(
    barram_por_pasta: dict[str, list[dict]], abertas: list[dict], execucao: str
) -> tuple[list[tuple[str, str]], list[int]]:
    """(issues a abrir como (título, corpo), números das issues a fechar)."""
    atuais: dict[str, tuple[dict, list[str]]] = {}
    for pasta, alertas in barram_por_pasta.items():
        for alerta in alertas:
            atuais.setdefault(alerta["ghsa"], (alerta, []))[1].append(pasta)
    ja_abertas = {
        ghsa: issue["number"]
        for issue in abertas
        if (ghsa := ghsa_do_titulo(issue["title"])) is not None
    }
    abrir = [
        (titulo(alerta), corpo(alerta, pastas, execucao))
        for ghsa, (alerta, pastas) in sorted(atuais.items())
        if ghsa not in ja_abertas
    ]
    fechar = sorted(numero for ghsa, numero in ja_abertas.items() if ghsa not in atuais)
    return abrir, fechar


def gh(*args: str) -> str:
    executavel = shutil.which("gh")
    if executavel is None:
        sys.exit("gh não encontrado no PATH.")
    proc = subprocess.run(
        [executavel, *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )
    if proc.returncode != 0:
        sys.exit(f"gh {' '.join(args)} falhou: {proc.stderr.strip()}")
    return proc.stdout


def ler_barram(pares: list[str]) -> dict[str, list[dict]]:
    barram: dict[str, list[dict]] = {}
    for par in pares:
        pasta, _, caminho = par.partition("=")
        with open(caminho, encoding="utf-8") as arquivo:
            barram[pasta] = json.load(arquivo)
    return barram


def main(pares: list[str]) -> int:
    execucao = (
        f"{os.environ.get('GITHUB_SERVER_URL', '')}/{os.environ.get('GITHUB_REPOSITORY', '')}"
        f"/actions/runs/{os.environ.get('GITHUB_RUN_ID', '')}"
    )
    busca = f'"{PREFIXO.strip()}" in:title'
    abertas = json.loads(
        gh(
            "issue",
            "list",
            "--state",
            "open",
            "--limit",
            "200",
            "--search",
            busca,
            # O repositório é público: só conta a issue que o próprio job abriu.
            "--author",
            AUTOR_DO_JOB,
            "--json",
            "number,title",
        )
    )
    abrir, fechar = planejar(ler_barram(pares), abertas, execucao)
    for titulo_da_issue, texto in abrir:
        print(gh("issue", "create", "--title", titulo_da_issue, "--body", texto).strip())
    for numero in fechar:
        gh("issue", "close", str(numero), "--comment", f"O alerta sumiu do npm audit ({execucao}).")
        print(f"fechada #{numero}")
    if not abrir and not fechar:
        print("Nada a abrir nem a fechar.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
