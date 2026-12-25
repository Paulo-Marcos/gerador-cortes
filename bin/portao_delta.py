"""Portão enxuto: o que decide o modo e o que o delta roda (D-1264, D-1269).

O portão completo leva de 7 a 21 min, um por vez nesta máquina, e o CI do GitHub roda
mais do que ele (a suíte inteira em Linux e Windows, o renderer, o npm audit) em ~8 min.
A D-1262 gastou 42 min de portão num commit que o CI já tinha provado em 7. Por isso o
ship roda só o que o delta pode ter quebrado: o CI é o juiz do merge, e a release roda
tudo (`rodar_portao` do `bin/release.py`, que não passa por aqui).

Contrato com o Guia (o plugin adota em paralelo; os nomes não mudam):
- `GUIA_GATE_MODE=full` força o completo; `delta` (ou ausente) deixa o portão decidir.
  Mesmo com `delta`, o que não é pequeno roda completo.
- `GUIA_GATE_BASE=<sha>`: o último head deste PR que passou pelo portão completo, ou o
  ponto da main de onde o PR saiu. Outro commit: completo.
- Sem `GUIA_GATE_BASE`, a base é o head mais recente DESTE PR (em
  `origin/<baseBranch>..HEAD`) que o `.guia/gate-passed.json` (o registro do
  `_gate.record_pass` do Guia, na `.guia` da árvore principal) diz que passou com os
  mesmos comandos e que não foi uma passagem enxuta. Sem nenhum, o ponto da main
  (`git merge-base HEAD origin/<baseBranch>`): é o primeiro ship. HEAD que não está à
  frente da main: completo.

Deltas não se encadeiam: a base é sempre algo que passou pelo COMPLETO (local, neste PR,
ou o CI, na main), e o teto vale para o acumulado desde ela. O Guia 0.12 grava toda
saída 0 do portão sem dizer o modo; para a passagem enxuta não virar base da próxima, o
próprio portão anota o modo de cada passagem em `.guia/gate-modos.jsonl` (uma linha por
passagem, só acrescentada; vale a última de cada tree); uma entrada do registro com
`"mode": "delta"` também não serve.

O delta só aceita o que sabe seguir: Python do backend (grafo de imports), o `src` do
frontend (menos a CSS, que só o build confere) e do renderer (`vitest related`) e texto
(docs, changelog). Quem lê o repositório como dado não aparece em grafo nenhum: esses
testes rodam sempre (`portao_leitores.py`), e entram também os que citam o nome de um
arquivo tocado. O que ainda escapar, o CI pega.
"""

from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import subprocess
from collections.abc import Iterable, Mapping
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

# O teto é do tamanho do PR, não da escolha dos testes: a do conjunto é a soma da de cada
# arquivo. Medido nos 150 últimos commits da main: 98 não tocam nada proibido; 12/400
# cobre 57, 25/1000 cobre 78, e 30/1500 só mais 5 (D-1269).
LIMITE_DE_ARQUIVOS = 25
LIMITE_DE_LINHAS = 1000
# Acima disto (~20 mil caracteres), a linha de comando do pytest se aproxima
# do limite do Windows (32 mil); roda o backend inteiro.
LIMITE_DE_TESTES_POR_NOME = 400
TIMEOUT_DO_GIT_S = 60
REGISTRO_DE_MODOS = "gate-modos.jsonl"

# Nunca pequeno: o que muda o ambiente, a coleta, o próprio portão ou um contrato
# que só o suíte inteiro confere.
NOMES_SENSIVEIS = (
    "package.json",
    "package-lock.json",
    "npm-shrinkwrap.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "pyproject.toml",
    "pytest.ini",
    "setup.cfg",
    "tox.ini",
    "conftest.py",
    ".importlinter",
)
PREFIXOS_DE_NOME_SENSIVEIS = (
    "requirements",
    "vitest.config.",
    "vitest.workspace.",
    "vite.config.",
    "tsconfig",
    "eslint.config.",
    ".eslintrc",
    "tailwind.config.",
    "postcss.config.",
)
PASTAS_SENSIVEIS = (".github/", "bin/", "backend/app/migrations/", ".guia/locks/")
ARQUIVOS_SENSIVEIS = ("backend/openapi.json",)
# Fora daqui (ex.: video-renderer/protocol, o worker Node, scripts), completo.
PASTAS_QUE_O_DELTA_SEGUE = ("frontend/src/", "video-renderer/src/", "docs/", "changelog.d/")

PASTA_DAS_CATRACAS_DO_FRONT = "src/shared/qualidade/__tests__"
CATRACA_DE_FUNCAO_DO_FRONT = f"{PASTA_DAS_CATRACAS_DO_FRONT}/tamanhoDeFuncao.test.ts"


class Mudanca(NamedTuple):
    caminho: str  # relativo à raiz, com `/`
    status: str  # a letra do `git diff --name-status` (A, M, D...)
    linhas: int | None  # somadas e tiradas; None para binário


class Veredito(NamedTuple):
    pequeno: bool
    motivo: str


class Decisao(NamedTuple):
    modo: str  # "delta" ou "completo"
    motivo: str
    base: str | None = None
    origem_da_base: str = ""
    mudancas: tuple[Mudanca, ...] = ()
    raiz: Path | None = None
    pasta_guia: Path | None = None
    arvore: str | None = None  # HEAD^{tree} com a árvore limpa
    head: str | None = None
    # base^{tree}: um commit vazio sobre a base tem outro SHA e o mesmo tree (D-1267)
    arvore_da_base: str | None = None


class PlanoDelta(NamedTuple):
    backend_tocado: bool
    frontend_tocado: bool
    testes_python: tuple[str, ...]  # relativos a backend/; vazio = backend inteiro
    # relativos a frontend/, para o `vitest related`; vazio = só a catraca de função
    arquivos_vitest: tuple[str, ...]


# --- o que é pequeno -----------------------------------------------------------------


def eh_sensivel(caminho: str) -> bool:
    nome = caminho.rsplit("/", 1)[-1]
    return (
        nome in NOMES_SENSIVEIS
        or nome.startswith(PREFIXOS_DE_NOME_SENSIVEIS)
        or nome.endswith(".lock")
        or caminho.startswith(PASTAS_SENSIVEIS)
        or caminho in ARQUIVOS_SENSIVEIS
    )


def _motivo_do_arquivo(mudanca: Mudanca) -> str | None:
    """Por que este arquivo sozinho já tira o delta do enxuto; None se ele cabe."""
    caminho = mudanca.caminho
    if mudanca.status not in ("A", "M"):
        return f"apaga ou renomeia {caminho}: quem o usava não aparece no diff"
    if eh_sensivel(caminho):
        return f"toca {caminho} (dependência, configuração, portão, migration ou contrato)"
    if mudanca.linhas is None:
        return f"toca o binário {caminho}"
    if caminho.startswith("frontend/src/") and caminho.endswith(".css"):
        # O Tailwind e o PostCSS só processam a CSS no `vite build`, que o delta não
        # roda: um `@apply` inválido passaria no lint, nos tipos e no vitest (D-1266).
        return f"toca a CSS {caminho}: só o `npm run build` a confere"
    if not _delta_segue(caminho):
        return f"toca {caminho}, fora do que o delta sabe seguir"
    return None


def _delta_segue(caminho: str) -> bool:
    """Python do backend, src do frontend e do renderer, docs, changelog e .md da raiz."""
    if caminho.startswith(("backend/app/", "backend/tests/")):
        return caminho.endswith(".py")
    return caminho.startswith(PASTAS_QUE_O_DELTA_SEGUE) or (
        "/" not in caminho and caminho.endswith(".md")
    )


def classificar_delta(mudancas: Iterable[Mudanca]) -> Veredito:
    """Pequeno = nenhum arquivo proibido e dentro dos dois tetos."""
    mudancas = list(mudancas)
    for mudanca in mudancas:
        motivo = _motivo_do_arquivo(mudanca)
        if motivo:
            return Veredito(False, motivo)
    if len(mudancas) > LIMITE_DE_ARQUIVOS:
        return Veredito(False, f"{len(mudancas)} arquivos (teto do delta: {LIMITE_DE_ARQUIVOS})")
    linhas = sum(m.linhas or 0 for m in mudancas)
    if linhas > LIMITE_DE_LINHAS:
        return Veredito(False, f"{linhas} linhas (teto do delta: {LIMITE_DE_LINHAS})")
    return Veredito(True, f"{len(mudancas)} arquivos, {linhas} linhas")


# --- de onde vem a base --------------------------------------------------------------


def impressao_dos_comandos(comandos: list[str]) -> str:
    """A mesma impressão do `_gate._fingerprint` do Guia: o registro vale para estes comandos."""
    return hashlib.sha256("\n".join(comandos).encode("utf-8")).hexdigest()[:16]


def _git(raiz: Path, ambiente: Mapping[str, str], *argumentos: str) -> str | None:
    """Saída do git sem espaço nas pontas; None se falhou."""
    try:
        feito = subprocess.run(
            ["git", *argumentos],
            cwd=raiz,
            env=dict(ambiente) or None,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=TIMEOUT_DO_GIT_S,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return feito.stdout.strip() if feito.returncode == 0 else None


def _ler_json(arquivo: Path) -> dict:
    try:
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return dados if isinstance(dados, dict) else {}


def _trees_enxutos(pasta_guia: Path | None) -> set[str]:
    """Os trees cuja última passagem anotada foi no delta."""
    try:
        linhas = (pasta_guia / REGISTRO_DE_MODOS).read_text(encoding="utf-8").splitlines()
    except (OSError, TypeError):
        return set()
    ultimo: dict[str, str] = {}
    for linha in linhas:
        try:
            entrada = json.loads(linha)
            ultimo[entrada["tree"]] = entrada["modo"]
        except (ValueError, KeyError, TypeError):
            continue  # linha cortada por uma escrita interrompida
    return {tree for tree, modo in ultimo.items() if modo == "delta"}


def _entrega(pasta_guia: Path | None) -> dict:
    return _ler_json(pasta_guia / "process.json").get("delivery") or {} if pasta_guia else {}


def _commits_do_pr(raiz: Path, ambiente: Mapping[str, str], entrega: dict) -> list[str]:
    """Do mais novo para o mais velho; vazio se a base remota não existe."""
    faixa = f"origin/{entrega.get('baseBranch') or 'main'}..HEAD"
    return (_git(raiz, ambiente, "rev-list", faixa) or "").split()


def _base_do_registro(raiz: Path, ambiente: Mapping[str, str], pasta_guia: Path) -> str | None:
    entrega = _entrega(pasta_guia)
    comandos = list((entrega.get("gate") or {}).get("full") or [])
    if not comandos:
        return None
    impressao, enxutos = impressao_dos_comandos(comandos), _trees_enxutos(pasta_guia)
    completos = {
        e.get("head")
        for e in _ler_json(pasta_guia / "gate-passed.json").get("passed") or []
        if e.get("gate") == impressao
        and e.get("mode", "full") == "full"
        and e.get("tree") not in enxutos
    }
    # O rev-list vem do mais novo para o mais velho: o primeiro aprovado é a base mais perto.
    commits = _commits_do_pr(raiz, ambiente, entrega)
    return next((sha for sha in commits if sha in completos), None)


def _base_da_main(raiz: Path, ambiente: Mapping[str, str], entrega: dict) -> str | None:
    """O ponto da main de onde o PR saiu; None se o HEAD não está à frente dela (D-1269).

    A main só recebe PR com o `CI ok` verde e a branch em dia (a proteção exige os dois):
    o tree da ponta, depois de cada merge, já passou pela suíte inteira, e o diff desde
    ali é o PR inteiro. Num lote por rebase, só os commits do meio não passaram sozinhos,
    e não é deles que um PR sai. O estado do CI daquele commit não é lido: o portão
    não depende da rede, e quem decide o merge é o CI do próprio PR.
    """
    ramo = f"origin/{entrega.get('baseBranch') or 'main'}"
    base = _git(raiz, ambiente, "merge-base", "HEAD", ramo)
    head = _git(raiz, ambiente, "rev-parse", "HEAD")
    return base if base and head and base != head else None


def _base_mais_perto(
    raiz: Path, ambiente: Mapping[str, str], pasta_guia: Path | None
) -> tuple[str | None, str]:
    """(a base, de onde ela veio): o último completo deste PR; sem ele, o ponto da main."""
    do_pr = _base_do_registro(raiz, ambiente, pasta_guia) if pasta_guia else None
    if do_pr:
        return do_pr, ".guia/gate-passed.json"
    return _base_da_main(raiz, ambiente, _entrega(pasta_guia)), "ponto da main"


def _base_explicita(
    raiz: Path, ambiente: Mapping[str, str], pedida: str, pasta_guia: Path | None
) -> str | None:
    """A base informada, se for o ponto da main ou um commit deste PR que não passou só no delta."""
    sha = _git(raiz, ambiente, "rev-parse", "--verify", "--quiet", f"{pedida}^{{commit}}")
    if sha and sha == _base_da_main(raiz, ambiente, _entrega(pasta_guia)):
        return sha
    if not sha or sha not in _commits_do_pr(raiz, ambiente, _entrega(pasta_guia)):
        return None
    arvore = _git(raiz, ambiente, "rev-parse", f"{sha}^{{tree}}")
    return sha if arvore and arvore not in _trees_enxutos(pasta_guia) else None


def _ler_mudancas(raiz: Path, ambiente: Mapping[str, str], base: str) -> tuple[Mudanca, ...] | None:
    """O diff base..HEAD; None se o git falhou (falha não pode virar "0 arquivos")."""
    # --no-renames: renomear vira apagar + criar, e apagar nunca é pequeno.
    # quotePath desligado: caminho com acento sairia entre aspas e em octal.
    diff = ("-c", "core.quotePath=false", "diff")
    faixa = (f"{base}..HEAD", "--no-renames", "--")
    status = _git(raiz, ambiente, *diff, "--name-status", *faixa)
    numeros = _git(raiz, ambiente, *diff, "--numstat", *faixa)
    if status is None or numeros is None:
        return None
    linhas: dict[str, int | None] = {}
    for linha in numeros.splitlines():
        somadas, tiradas, caminho = linha.split("\t", 2)
        linhas[caminho] = None if "-" in (somadas, tiradas) else int(somadas) + int(tiradas)
    mudancas = []
    for linha in status.splitlines():
        letra, caminho = linha.split("\t", 1)
        mudancas.append(Mudanca(caminho, letra[0], linhas.get(caminho)))
    return tuple(mudancas)


def _pasta_guia(raiz: Path, ambiente: Mapping[str, str]) -> Path | None:
    """A `.guia` da árvore principal: é lá que o Guia grava, mesmo rodando de um worktree."""
    comum = _git(raiz, ambiente, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return Path(comum).parent / ".guia" if comum else None


def decidir_modo(raiz: Path, ambiente: Mapping[str, str]) -> Decisao:
    """Completo, salvo quando há base confiável e o delta desde ela é pequeno."""
    pedido = (ambiente.get("GUIA_GATE_MODE") or "").strip().lower()
    if pedido == "full":
        completo = Decisao("completo", "GUIA_GATE_MODE=full")
    elif pedido not in ("", "delta"):
        completo = Decisao(
            "completo", f"GUIA_GATE_MODE={pedido!r} desconhecido (vale delta ou full)"
        )
    else:
        completo = None
    # Sem `.git` não há o que comparar, e nenhum git é chamado (os testes do D-1078
    # trocam o subprocess por dublê numa pasta qualquer).
    if not (raiz / ".git").exists():
        return completo or Decisao("completo", "sem repositório git")
    sujo = _git(raiz, ambiente, "status", "--porcelain")
    pasta_guia = _pasta_guia(raiz, ambiente)
    estado = {
        "raiz": raiz,
        "pasta_guia": pasta_guia,
        "arvore": None if sujo else _git(raiz, ambiente, "rev-parse", "HEAD^{tree}"),
        "head": _git(raiz, ambiente, "rev-parse", "HEAD"),
    }
    if completo:
        return completo._replace(**estado)
    if sujo is None or sujo:
        return Decisao("completo", "árvore com mudança não commitada", **estado)
    if not (pasta_guia and estado["arvore"]):
        # O enxuto que não se pode anotar viraria base do próximo.
        return Decisao("completo", "o git não disse o tree do HEAD ou a pasta do Guia", **estado)
    pedida = (ambiente.get("GUIA_GATE_BASE") or "").strip()
    if pedida:
        base, origem = _base_explicita(raiz, ambiente, pedida, pasta_guia), "GUIA_GATE_BASE"
        if base is None:
            motivo = (
                f"GUIA_GATE_BASE={pedida} não é um commit deste PR que passou no completo "
                "nem o ponto da main de onde ele saiu"
            )
            return Decisao("completo", motivo, **estado)
    else:
        base, origem = _base_mais_perto(raiz, ambiente, pasta_guia)
    if base is None:
        return Decisao("completo", "sem base: o HEAD não está à frente da main remota", **estado)
    mudancas = _ler_mudancas(raiz, ambiente, base)
    if mudancas is None:
        return Decisao("completo", f"não consegui ler o diff desde {base[:12]}", **estado)
    veredito = classificar_delta(mudancas)
    modo = "delta" if veredito.pequeno else "completo"
    estado["arvore_da_base"] = _git(raiz, ambiente, "rev-parse", f"{base}^{{tree}}")
    return Decisao(modo, veredito.motivo, base, origem, mudancas, **estado)


def registrar_passagem(decisao: Decisao) -> None:
    """Acrescenta uma linha com o modo em que o tree passou; vale a última de cada tree.

    Só acrescentar (nunca reescrever) deixa dois worktrees passarem juntos sem um
    apagar a anotação do outro. Base com o mesmo tree do HEAD não anota: o tree já
    passou no completo e o delta vazio não o rebaixa. Compara o tree, não o commit:
    um commit vazio sobre a base anotaria o tree dela como enxuto, e o próximo ship
    perderia a base sem motivo (D-1267). Levanta OSError se não gravou: o portão
    reprova o delta, que sem a anotação poderia virar base.
    """
    if not (decisao.pasta_guia and decisao.arvore and decisao.pasta_guia.is_dir()):
        return
    # A base informada não traz prova de que passou no completo: essa sempre se anota.
    informada = decisao.origem_da_base == "GUIA_GATE_BASE"
    if decisao.modo == "delta" and not informada and decisao.arvore_da_base == decisao.arvore:
        return
    agora = datetime.now().astimezone().isoformat(timespec="seconds")
    entrada = {"tree": decisao.arvore, "modo": decisao.modo, "head": decisao.head}
    linha = json.dumps({**entrada, "base": decisao.base, "at": agora}) + "\n"
    with open(decisao.pasta_guia / REGISTRO_DE_MODOS, "a", encoding="utf-8") as registro:
        registro.write(linha)


# --- o que o delta roda --------------------------------------------------------------


def _modulo_do_arquivo(relativo: Path) -> str:
    """`app/services/caso.py` -> `app.services.caso`; `__init__.py` é o pacote."""
    partes = list(relativo.with_suffix("").parts)
    if partes[-1] == "__init__":
        partes.pop()
    return ".".join(partes)


def _importados(arvore: ast.Module, modulo: str, eh_pacote: bool) -> set[str]:
    """Os módulos que um arquivo importa, com os relativos resolvidos."""
    pacote = modulo if eh_pacote else modulo.rpartition(".")[0]
    nomes: set[str] = set()
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            nomes.update(alias.name for alias in no.names)
        elif isinstance(no, ast.ImportFrom):
            origem = no.module or ""
            if no.level:
                subir = pacote.split(".")[: len(pacote.split(".")) - (no.level - 1)]
                origem = ".".join([*subir, origem] if origem else subir)
            nomes.add(origem)
            # `from pacote import modulo`: o nome importado pode ser um submódulo.
            nomes.update(f"{origem}.{alias.name}" for alias in no.names)
    return nomes


def _com_os_pacotes(modulo: str) -> set[str]:
    """Importar `a.b.c` executa `a/__init__` e `a/b/__init__`."""
    partes = modulo.split(".")
    return {".".join(partes[:fim]) for fim in range(1, len(partes) + 1)}


def _grafo_reverso(backend: Path) -> tuple[dict[str, set[str]], dict[str, Path]]:
    """(quem importa cada módulo, o arquivo de cada módulo) de backend/app e backend/tests."""
    arquivos: dict[str, Path] = {}
    for pasta in ("app", "tests"):
        for arquivo in (backend / pasta).rglob("*.py"):
            arquivos[_modulo_do_arquivo(arquivo.relative_to(backend))] = arquivo
    importadores: dict[str, set[str]] = {}
    for modulo, arquivo in arquivos.items():
        try:
            arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError):
            continue  # o ruff e o pytest acusam; aqui só não se segue o que ele importa
        for importado in _importados(arvore, modulo, arquivo.name == "__init__.py"):
            for alvo in _com_os_pacotes(importado):
                if alvo in arquivos and alvo != modulo:
                    importadores.setdefault(alvo, set()).add(modulo)
    return importadores, arquivos


def _eh_conftest(modulo: str) -> bool:
    return modulo.rpartition(".")[2] == "conftest"


def _alcance(importadores: dict[str, set[str]], inicio: list[str]) -> set[str]:
    """Os módulos tocados e quem os importa, por tabela; o conftest não propaga (ver abaixo)."""
    alcancados: set[str] = set()
    pendentes = list(inicio)
    while pendentes:
        modulo = pendentes.pop()
        if modulo not in alcancados:
            alcancados.add(modulo)
            pendentes.extend(m for m in importadores.get(modulo, ()) if not _eh_conftest(m))
    return alcancados


def selecionar_testes_python(raiz: Path, tocados: Iterable[str]) -> list[str]:
    """Os test_*.py (relativos a backend/) tocados ou que importam um tocado, mesmo por tabela.

    O conftest.py que importa DIRETAMENTE um tocado vale para toda a pasta dele: as
    fixtures chegam aos testes sem import. Por tabela, não: o conftest da raiz importa
    a `fabrica_de_shorts` para isolar o estado, e dela se chega a quase todo o backend
    (medido: tocar `ciclo_corte.py` selecionava 553 de 559 arquivos). Quem usa o
    comportamento do tocado aparece pelos próprios imports; o CI roda o resto.
    """
    backend = raiz / "backend"
    importadores, arquivos = _grafo_reverso(backend)
    inicio = [
        _modulo_do_arquivo(Path(c).relative_to("backend"))
        for c in tocados
        if c.startswith("backend/") and c.endswith(".py")
    ]
    testes = {
        arquivos[m]
        for m in _alcance(importadores, inicio) & arquivos.keys()
        if m.startswith("tests.") and arquivos[m].name.startswith("test_")
    }
    for modulo in inicio:
        for conftest in filter(_eh_conftest, importadores.get(modulo, ())):
            testes.update(arquivos[conftest].parent.rglob("test_*.py"))
    return sorted(t.relative_to(backend).as_posix() for t in testes)


def _ler_texto(arquivo: Path) -> str:
    try:
        return arquivo.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def citantes(raiz: Path, tocados: Iterable[str]) -> tuple[list[str], list[str]]:
    """(backend, frontend): arquivos de teste cujo texto cita o nome de um tocado.

    Os testes de acordo leem o arquivo do outro lado pelo caminho, sem importá-lo
    (`ganchoDoShort.test.ts` lê `backend/app/domain/short/gancho_short.py`;
    `test_instrucao_json_d1018.py` lê `frontend/src/lib/manualPrompt.ts`): nem o grafo
    nem o `vitest related` os acham. Caminhos relativos à raiz.
    """
    nomes = {c.rsplit("/", 1)[-1] for c in tocados}
    if not nomes:
        return [], []

    def quem_cita(arquivos: Iterable[Path]) -> list[str]:
        return sorted(
            a.relative_to(raiz).as_posix()
            for a in arquivos
            if any(nome in _ler_texto(a) for nome in nomes)
        )

    testes_do_front = (
        a
        for a in (raiz / "frontend" / "src").rglob("*")
        if a.is_file() and (".test." in a.name or "__tests__" in a.parts)
    )
    return quem_cita((raiz / "backend" / "tests").rglob("*.py")), quem_cita(testes_do_front)


def _carregar_leitores():
    """O `portao_leitores.py` ao lado: quem carrega este arquivo pelo caminho não tem
    `bin/` no `sys.path` (o mesmo motivo do `carregar_delta` do `portao.py`)."""
    arquivo = Path(__file__).with_name("portao_leitores.py")
    spec = importlib.util.spec_from_file_location("portao_leitores", arquivo)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def montar_plano(raiz: Path, decisao: Decisao) -> PlanoDelta:
    caminhos = [m.caminho for m in decisao.mudancas]
    cita_backend, cita_frontend = citantes(raiz, caminhos)
    leitores = _carregar_leitores()
    sempre_backend = leitores.leitores_do_backend(raiz)
    sempre_frontend = leitores.leitores_do_frontend(raiz)
    backend_tocado = any(c.startswith("backend/") for c in caminhos)
    frontend = [c.removeprefix("frontend/") for c in caminhos if c.startswith("frontend/src/")]
    # O vitest do frontend importa o renderer pelo alias `@video-renderer`: o `related`
    # recebe o arquivo pelo caminho visto de frontend/.
    frontend += [f"../{c}" for c in caminhos if c.startswith("video-renderer/src/")]
    # A camada de varredura: os test_*.py da raiz de backend/tests leem o repositório
    # inteiro (catracas de tamanho, docs, CI, travas, encoding) e não aparecem no grafo.
    varredura = sorted(f"tests/{a.name}" for a in (raiz / "backend" / "tests").glob("test_*.py"))
    partida = [*caminhos, *cita_backend, *sempre_backend]
    testes = sorted({*varredura, *selecionar_testes_python(raiz, partida)})
    if len(testes) > LIMITE_DE_TESTES_POR_NOME:
        testes = []
    catracas = sorted(
        f"{PASTA_DAS_CATRACAS_DO_FRONT}/{a.name}"
        for a in (raiz / "frontend" / PASTA_DAS_CATRACAS_DO_FRONT).glob("*.test.ts*")
    )
    ligados = [c.removeprefix("frontend/") for c in (*cita_frontend, *sempre_frontend)]
    if frontend:
        vitest = {*frontend, *catracas, *ligados}
    else:  # frontend intocado: a catraca de função, quem lê o repositório e quem cita o tocado
        vitest = {CATRACA_DE_FUNCAO_DO_FRONT, *ligados} if ligados else set()
    return PlanoDelta(backend_tocado, bool(frontend), tuple(testes), tuple(sorted(vitest)))


def anunciar(decisao: Decisao) -> str:
    """A linha que diz, em voz alta, qual portão rodou e por quê."""
    if decisao.modo == "completo":
        return f"== Portão COMPLETO: {decisao.motivo}."
    base = (decisao.base or "")[:12]
    return f"== Portão DELTA desde {base} ({decisao.origem_da_base}): {decisao.motivo}."
