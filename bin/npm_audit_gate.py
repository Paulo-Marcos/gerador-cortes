"""Portão do `npm audit` com exceções datadas (D-872).

O CI barra alerta alto ou crítico desde a D-808. O `npm audit` não aceita
exceção: um alerta sem versão corrigida reprova todo PR, sem que nada se possa
fazer no PR. Este script roda o `npm audit --json` e barra o mesmo que antes,
menos os GHSA listados em `EXCECOES`, cada um com o motivo e a data para rever.
Exceção vencida volta a barrar: a lista não vira um esquecimento.

D-1265: alerta alto só barra o PR que mexe nas dependências desta pasta
(`package.json`, `package-lock.json` ou `npm-shrinkwrap.json`). Em 01/12 a fila
congelou duas vezes porque um aviso NOVO numa biblioteca que nenhum PR tocou
deixou vermelho todo PR, e o conserto teve de esperar na mesma fila. Sem mexer
no lock, o PR não trouxe o alerta nem consegue tirá-lo: o CI avisa com os GHSA
e deixa passar. Vale também para a exceção vencida: ela volta a barrar no PR que
mexe nas dependências e na rodada agendada, e nos outros PR vira aviso.
Quando não dá para saber o diff, o portão continua estrito.

Uso (na pasta do pacote): python3 ../bin/npm_audit_gate.py [--base REF] [--json-barram ARQ]
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping
from datetime import UTC, date, datetime
from typing import NamedTuple

SEVERIDADES_QUE_BARRAM = {"high", "critical"}
# O shrinkwrap, quando existe, é o que o `npm ci` e o `npm audit` leem no lugar do lock.
ARQUIVOS_DE_DEPENDENCIA = ("package.json", "package-lock.json", "npm-shrinkwrap.json")


class Excecao(NamedTuple):
    motivo: str
    rever_em: date


EXCECOES: dict[str, Excecao] = {
    "GHSA-vfj7-8cjw-p6xm": Excecao(
        motivo=(
            "braces <=3.0.3 (DoS por padrão muito aninhado) não tem versão corrigida. "
            "Entra pelo Tailwind 3 (chokidar, micromatch, fast-glob), que só lê os globs "
            "do próprio config no build, nunca entrada de fora. Sai com o Tailwind 4, "
            "que não usa braces."
        ),
        rever_em=date(2027, 1, 3),
    ),
    "GHSA-fc5q-39xc-vjpf": Excecao(
        motivo=(
            "picomatch <=4.0.7 (ReDoS por extglob repetido, como +(*)) não tem versão "
            "corrigida: 4.0.7 é a última publicada. O ataque exige que o padrão glob venha "
            "de fora. Aqui só entra por ferramenta de desenvolvimento (Tailwind 3 via "
            "chokidar e micromatch, Vite, Vitest, typescript-eslint), que compila os globs "
            "do próprio config e os padrões fixos do Vite, sem extglob; nada vai para o "
            "bundle nem para o render. Sai com versão corrigida do picomatch (o Tailwind 4 "
            "tira só o caminho do chokidar e do micromatch)."
        ),
        rever_em=date(2027, 1, 3),
    ),
}


class Alerta(NamedTuple):
    ghsa: str
    pacote: str
    severidade: str
    titulo: str


def alertas_do_relatorio(relatorio: dict) -> list[Alerta]:
    """Os avisos de segurança do relatório, um por GHSA.

    Em `via`, um dict é o aviso; uma string é só o nome da dependência
    vulnerável, cujo aviso já aparece na entrada dela.
    """
    vistos: dict[str, Alerta] = {}
    for pacote in relatorio.get("vulnerabilities", {}).values():
        for via in pacote.get("via", []):
            if not isinstance(via, dict):
                continue
            ghsa = str(via.get("url", "")).rsplit("/", 1)[-1] or str(via.get("source"))
            vistos.setdefault(
                ghsa,
                Alerta(ghsa, via.get("name", "?"), via.get("severity", "?"), via.get("title", "")),
            )
    return sorted(vistos.values())


def separar(
    alertas: list[Alerta], hoje: date, excecoes: dict[str, Excecao] = EXCECOES
) -> tuple[list[Alerta], list[Alerta]]:
    """Divide os alertas que barram em (barram, aceitos por exceção vigente)."""
    barram: list[Alerta] = []
    aceitos: list[Alerta] = []
    for alerta in alertas:
        if alerta.severidade not in SEVERIDADES_QUE_BARRAM:
            continue
        excecao = excecoes.get(alerta.ghsa)
        if excecao and hoje <= excecao.rever_em:
            aceitos.append(alerta)
        else:
            barram.append(alerta)
    return barram, aceitos


def rodar_npm_audit() -> dict:
    npm = shutil.which("npm")
    if npm is None:
        sys.exit("npm não encontrado no PATH.")
    proc = subprocess.run(
        [npm, "audit", "--json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=300,
        check=False,
    )
    # O npm audit sai com 1 quando acha vulnerabilidade: esperado, o JSON vem igual.
    try:
        relatorio = json.loads(proc.stdout)
    except json.JSONDecodeError:
        print(proc.stdout)
        print(proc.stderr, file=sys.stderr)
        sys.exit("npm audit não devolveu JSON.")
    if "error" in relatorio:
        sys.exit(f"npm audit falhou: {relatorio['error']}")
    return relatorio


class Decisao(NamedTuple):
    """Se os alertas altos desta pasta barram o CI, e por quê."""

    barra: bool
    motivo: str


ESTRITO = Decisao(True, "diff não informado: portão estrito")

Git = Callable[..., str]


def rodar_git(*args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {proc.stderr.strip() or proc.returncode}")
    return proc.stdout


def decidir_pelo_diff(base: str, git: Git) -> Decisao:
    """Barra se algum `ARQUIVOS_DE_DEPENDENCIA` desta pasta mudou desde `base`.

    Compara com a árvore de trabalho: localmente, a mudança ainda não commitada conta.
    """
    mudados = git("diff", "--name-only", base, "--", *ARQUIVOS_DE_DEPENDENCIA).split()
    if mudados:
        return Decisao(True, f"a mudança mexe em {', '.join(mudados)} (base {base[:12]})")
    return Decisao(
        False,
        f"a mudança não mexe em {' nem '.join(ARQUIVOS_DE_DEPENDENCIA)} desta pasta"
        f" (base {base[:12]})",
    )


def base_do_pr(git: Git) -> str:
    """O primeiro pai do merge que o CI do PR testa: a main contra a qual o PR entra.

    O checkout do CI é raso, só o merge, sem os pais. O `cat-file` lê os pais no
    próprio objeto e o fetch traz só aquele commit.
    """
    cabecalho = git("cat-file", "-p", "HEAD").split("\n\n", 1)[0]
    pais = [linha.split()[1] for linha in cabecalho.splitlines() if linha.startswith("parent ")]
    if len(pais) != 2:
        raise RuntimeError(f"HEAD não é o merge do PR ({len(pais)} pai(s))")
    git("fetch", "--no-tags", "--depth=1", "origin", pais[0])
    return pais[0]


def decidir(base: str | None, env: Mapping[str, str], git: Git = rodar_git) -> Decisao:
    """Quando os alertas altos barram (D-1265).

    - base explícita (`--base` ou NPM_AUDIT_BASE): pelo diff desde o merge-base dela;
    - PR no GitHub: pelo diff do merge contra a main, lido das variáveis que o
      próprio GitHub põe em todo passo (o workflow não precisa passar nada);
    - push na main: avisa. O commit já passou pelo portão no PR; barrar agora só
      pinta a main de vermelho, sem que esse commit possa consertar. Quem age é o
      job agendado que abre a issue do GHSA, e a rodada semanal, que é estrita;
    - rodada agendada ou manual: estrita, é o alarme;
    - fora do CI: pelo diff desde a origin/main.
    O diff que não se descobre deixa o portão estrito.
    """
    evento = env.get("GITHUB_EVENT_NAME", "")
    base = base or env.get("NPM_AUDIT_BASE") or None
    try:
        if base:
            return decidir_pelo_diff(git("merge-base", base, "HEAD").strip(), git)
        if evento == "pull_request":
            return decidir_pelo_diff(base_do_pr(git), git)
        if evento == "push":
            return Decisao(False, "push na main: o PR já passou pelo portão")
        if evento:
            return Decisao(True, f"rodada {evento}: portão estrito, é o alarme")
        return decidir_pelo_diff(git("merge-base", "origin/main", "HEAD").strip(), git)
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as erro:
        return Decisao(True, f"não deu para saber o diff ({erro}): portão estrito")


def julgar(barram: list[Alerta], decisao: Decisao) -> int:
    """Reprova pelos alertas altos ou só avisa, conforme a decisão."""
    if not decisao.barra:
        for alerta in barram:
            print(
                f"::warning title=npm audit {alerta.ghsa}::{alerta.pacote} ({alerta.severidade})"
                f" — {alerta.titulo}. Não barra: {decisao.motivo}. Pede hotfix."
            )
        print(
            f"\nAVISO: {len(barram)} alerta(s) alto(s) ou crítico(s) fora das exceções:"
            f" {', '.join(a.ghsa for a in barram)}. Não barra porque {decisao.motivo}."
            " Corrija num hotfix que suba a dependência."
        )
        return 0
    for alerta in barram:
        vencida = alerta.ghsa in EXCECOES
        motivo = (
            f"exceção vencida em {EXCECOES[alerta.ghsa].rever_em}" if vencida else "sem exceção"
        )
        print(
            f"BARRA: {alerta.ghsa} ({alerta.pacote}, {alerta.severidade}) — {alerta.titulo} [{motivo}]"
        )
    print(
        f"\n{len(barram)} alerta(s) alto(s) ou crítico(s); barra porque {decisao.motivo}."
        " Corrija ou reveja a exceção."
    )
    return 1


def gravar_barram(barram: list[Alerta], caminho: str) -> None:
    """Os alertas que barrariam, para o job agendado abrir uma issue por GHSA."""
    with open(caminho, "w", encoding="utf-8") as arquivo:
        json.dump([a._asdict() for a in barram], arquivo, ensure_ascii=False, indent=2)


def main(
    hoje: date | None = None,
    decidir_agora: Callable[[], Decisao] = lambda: ESTRITO,
    json_barram: str | None = None,
) -> int:
    """`decidir_agora` só roda com alerta alto: sem ele, nenhum git nem fetch."""
    hoje = hoje or datetime.now(UTC).date()
    barram, aceitos = separar(alertas_do_relatorio(rodar_npm_audit()), hoje)
    for alerta in aceitos:
        excecao = EXCECOES[alerta.ghsa]
        print(f"aceito até {excecao.rever_em}: {alerta.ghsa} ({alerta.pacote}) — {excecao.motivo}")
    if json_barram:
        gravar_barram(barram, json_barram)
    if not barram:
        print("\nNenhum alerta alto ou crítico fora das exceções vigentes.")
        return 0
    return julgar(barram, decidir_agora())


def ler_argumentos(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", help="ref contra a qual medir o diff (padrão: o do CI)")
    parser.add_argument("--json-barram", help="grava aqui os alertas que barrariam")
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = ler_argumentos(sys.argv[1:])
    sys.exit(
        main(
            decidir_agora=lambda: decidir(args.base, os.environ),
            json_barram=args.json_barram,
        )
    )
