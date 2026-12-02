"""O portão enxuto do re-ship: quando o delta é pequeno, só o que ele pode quebrar (D-1264).

Medido em 01/12: 9 re-ships depois de achado de auditoria, cada um com o portão
completo (~19 min). O `bin/portao.py` passa a comparar o HEAD com o último head
deste PR que passou pelo portão COMPLETO e, se a diferença for pequena, roda só
lint e tipos do lado tocado, a camada de varredura do backend (catracas, docs,
CI, travas), os testes tocados e os que importam os arquivos tocados.

Três peças, três grupos de teste:
- o classificador do que é "pequeno" (puro);
- a resolução da base (`GUIA_GATE_BASE`, `GUIA_GATE_MODE`, `.guia/gate-passed.json`),
  num repositório git de verdade, isolado da configuração da máquina;
- a seleção dos testes Python pelo grafo de imports e os passos que o portão roda.
"""

import importlib.util
import json
import os
import subprocess
from pathlib import Path

import pytest

_BIN = Path(__file__).resolve().parents[2] / "bin"


def _carregar(nome: str):
    spec = importlib.util.spec_from_file_location(nome, _BIN / f"{nome}.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


portao = _carregar("portao")
delta = portao.carregar_delta()  # o mesmo módulo que o portão usa

Mudanca = delta.Mudanca


def _m(caminho: str, linhas: int | None = 10, status: str = "M"):
    return Mudanca(caminho, status, linhas)


# --- o que é "pequeno" -----------------------------------------------------------


def test_delta_de_codigo_e_teste_dentro_do_teto_e_pequeno():
    veredito = delta.classificar_delta(
        [
            _m("backend/app/services/publicacao.py"),
            _m("backend/tests/services/test_publicacao_d999.py", status="A"),
            _m("frontend/src/features/cortes/Lista.tsx"),
            _m("docs/qualidade.md"),
            _m("changelog.d/D-999.md", status="A"),
        ]
    )

    assert veredito.pequeno, veredito.motivo


def test_delta_vazio_e_pequeno():
    assert delta.classificar_delta([]).pequeno


@pytest.mark.parametrize(
    "caminho",
    [
        "frontend/package-lock.json",
        "video-renderer/package.json",
        "frontend/package.json",
        "backend/requirements.txt",
        "backend/requirements-dev.in",
        "backend/pyproject.toml",
        "backend/pytest.ini",
        "backend/tests/conftest.py",
        "backend/tests/services/conftest.py",
        "frontend/vitest.config.ts",
        "frontend/vite.config.ts",
        "frontend/tsconfig.json",
        "frontend/.eslintrc.cjs",
        ".github/workflows/ci.yml",
        "bin/portao.py",
        "bin/check-lock.py",
        "backend/app/migrations/migration_011_novo.py",
        "backend/openapi.json",
        ".guia/locks/testes.json",
    ],
)
def test_nunca_e_pequeno_quando_toca_dependencia_config_gate_migration_ou_contrato(caminho):
    veredito = delta.classificar_delta([_m("backend/app/x.py"), _m(caminho, linhas=1)])

    assert not veredito.pequeno
    assert caminho in veredito.motivo


@pytest.mark.parametrize("status", ["D", "R"])
def test_apagar_ou_renomear_nunca_e_pequeno(status):
    """Quem importava o arquivo apagado não aparece no grafo: o delta não sabe segui-lo."""
    veredito = delta.classificar_delta([_m("backend/app/velho.py", status=status)])

    assert not veredito.pequeno
    assert "backend/app/velho.py" in veredito.motivo


def test_arquivo_binario_nunca_e_pequeno():
    veredito = delta.classificar_delta([_m("frontend/src/assets/logo.png", linhas=None)])

    assert not veredito.pequeno
    assert "logo.png" in veredito.motivo


@pytest.mark.parametrize(
    "caminho",
    ["backend/app/editorial/scaffold.yaml", "frontend/index.html", "frontend/public/x.svg"],
)
def test_dado_do_backend_ou_frontend_fora_do_src_nunca_e_pequeno(caminho):
    """Quem lê esses arquivos não os importa: nem o grafo nem o vitest related os acham."""
    veredito = delta.classificar_delta([_m(caminho)])

    assert not veredito.pequeno
    assert caminho in veredito.motivo


def test_teto_de_arquivos():
    no_teto = [_m(f"backend/app/m{i}.py", linhas=1) for i in range(delta.LIMITE_DE_ARQUIVOS)]

    assert delta.classificar_delta(no_teto).pequeno
    veredito = delta.classificar_delta([*no_teto, _m("backend/app/mais_um.py", linhas=1)])
    assert not veredito.pequeno
    assert str(delta.LIMITE_DE_ARQUIVOS + 1) in veredito.motivo


def test_teto_de_linhas():
    assert delta.classificar_delta([_m("backend/app/a.py", delta.LIMITE_DE_LINHAS)]).pequeno
    veredito = delta.classificar_delta(
        [_m("backend/app/a.py", delta.LIMITE_DE_LINHAS), _m("backend/app/b.py", 1)]
    )
    assert not veredito.pequeno
    assert str(delta.LIMITE_DE_LINHAS + 1) in veredito.motivo


# --- de onde vem a base ------------------------------------------------------------

GATE = ["python bin/portao.py"]


class Repo:
    """Repositório de mentira com `origin/main`, isolado da configuração de git da máquina."""

    def __init__(self, pasta: Path) -> None:
        self.pasta = pasta / "repo"
        self.pasta.mkdir()
        config = pasta / "gitconfig"
        config.write_text("[user]\n\tname = Teste\n\temail = t@exemplo.invalid\n", encoding="utf-8")
        self.ambiente = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "GUIA_"))}
        self.ambiente |= {"GIT_CONFIG_GLOBAL": str(config), "GIT_CONFIG_NOSYSTEM": "1"}
        self.git("init", "--quiet", "--initial-branch=main")
        self.escrever(".gitignore", ".guia/\n")
        self.escrever("backend/app/__init__.py", "")
        self.main = self.commit("base")
        self.git("update-ref", "refs/remotes/origin/main", self.main)
        self.git("switch", "--quiet", "-c", "d-999-pr")
        self.guia = self.pasta / ".guia"
        self.guia.mkdir()
        processo = {"delivery": {"baseBranch": "main", "gate": {"full": GATE}}}
        (self.guia / "process.json").write_text(json.dumps(processo), encoding="utf-8")

    def git(self, *argumentos: str) -> str:
        return subprocess.run(
            ["git", *argumentos],
            cwd=self.pasta,
            env=self.ambiente,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
            timeout=60,
        ).stdout.strip()

    def escrever(self, caminho: str, texto: str) -> None:
        arquivo = self.pasta / caminho
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(texto, encoding="utf-8")

    def commit(self, mensagem: str) -> str:
        self.git("add", "--all")
        self.git("commit", "--quiet", "-m", mensagem)
        return self.git("rev-parse", "HEAD")

    def passou(self, head: str, comandos: list[str] = GATE, **extra) -> None:
        """Grava a passagem como o `_gate.record_pass` do Guia grava."""
        arquivo = self.guia / "gate-passed.json"
        dados = json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else {}
        entrada = {
            "tree": self.git("rev-parse", f"{head}^{{tree}}"),
            "gate": delta.impressao_dos_comandos(comandos),
            "head": head,
            "at": "2026-12-01T10:00:00-03:00",
            **extra,
        }
        dados.setdefault("passed", []).append(entrada)
        arquivo.write_text(json.dumps(dados), encoding="utf-8")

    def decidir(self, **variaveis: str):
        return delta.decidir_modo(self.pasta, self.ambiente | variaveis)


@pytest.fixture
def repo(tmp_path) -> Repo:
    return Repo(tmp_path)


def _mudar(repo: Repo, caminho: str, texto: str = "x = 1\n") -> str:
    repo.escrever(caminho, texto)
    return repo.commit(f"muda {caminho}")


def test_sem_portao_completo_neste_pr_a_base_e_o_ponto_da_main(repo):
    """Desde a D-1269, o primeiro ship mede o PR inteiro a partir da main."""
    _mudar(repo, "backend/app/a.py")

    decisao = repo.decidir()

    assert decisao.modo == "delta", decisao.motivo
    assert decisao.base == repo.main


def test_a_base_e_o_ultimo_head_do_pr_que_passou_no_completo(repo):
    primeiro = _mudar(repo, "backend/app/a.py")
    repo.passou(primeiro)
    segundo = _mudar(repo, "backend/app/b.py")
    repo.passou(segundo)
    _mudar(repo, "backend/tests/test_b.py", "def test_b():\n    pass\n")

    decisao = repo.decidir()

    assert decisao.modo == "delta", decisao.motivo
    assert decisao.base == segundo
    assert "gate-passed.json" in decisao.origem_da_base
    assert [m.caminho for m in decisao.mudancas] == ["backend/tests/test_b.py"]


def test_passagem_num_commit_da_main_nao_vem_do_registro(repo):
    """O registro só vale para commit deste PR; a main serve de base pelo CI (D-1269)."""
    repo.passou(repo.main)
    _mudar(repo, "backend/app/a.py")

    decisao = repo.decidir()

    assert decisao.base == repo.main
    assert "gate-passed.json" not in decisao.origem_da_base


def test_passagem_com_outros_comandos_no_portao_nao_serve(repo):
    head = _mudar(repo, "backend/app/a.py")
    repo.passou(head, comandos=["python bin/outro.py"])
    _mudar(repo, "backend/app/b.py")

    assert repo.decidir().base == repo.main


def test_passagem_enxuta_nao_vira_base(repo):
    """A base é o último COMPLETO: deltas não se encadeiam, o teto vale para o acumulado."""
    completo = _mudar(repo, "backend/app/a.py")
    repo.passou(completo)
    enxuto = _mudar(repo, "backend/app/b.py")
    repo.passou(enxuto, mode="delta")
    _mudar(repo, "backend/app/c.py")

    decisao = repo.decidir()

    assert decisao.base == completo
    assert len(decisao.mudancas) == 2


def test_o_registro_do_proprio_portao_marca_a_passagem_enxuta(repo):
    """O Guia 0.12 grava toda saída 0 sem dizer o modo: o portão guarda os trees enxutos."""
    completo = _mudar(repo, "backend/app/a.py")
    repo.passou(completo)
    _mudar(repo, "backend/app/b.py")
    decisao = repo.decidir()
    assert decisao.modo == "delta"
    delta.registrar_passagem(decisao)
    enxuto = repo.git("rev-parse", "HEAD")
    repo.passou(enxuto)  # o Guia grava a saída 0 do delta como passagem qualquer
    _mudar(repo, "backend/app/c.py")

    assert repo.decidir().base == completo


def test_completo_no_mesmo_tree_apaga_a_marca_de_enxuto(repo):
    completo = _mudar(repo, "backend/app/a.py")
    repo.passou(completo)
    _mudar(repo, "backend/app/b.py")
    delta.registrar_passagem(repo.decidir())
    refeito = repo.decidir(GUIA_GATE_MODE="full")
    delta.registrar_passagem(refeito)
    head = repo.git("rev-parse", "HEAD")
    repo.passou(head)
    _mudar(repo, "backend/app/c.py")

    assert repo.decidir().base == head


def test_guia_gate_base_explicito_vence_o_registro(repo):
    primeiro = _mudar(repo, "backend/app/a.py")
    segundo = _mudar(repo, "backend/app/b.py")
    repo.passou(segundo)
    _mudar(repo, "backend/app/c.py")

    decisao = repo.decidir(GUIA_GATE_BASE=primeiro)

    assert decisao.modo == "delta"
    assert decisao.base == primeiro
    assert "GUIA_GATE_BASE" in decisao.origem_da_base


def test_guia_gate_base_que_nao_e_ancestral_roda_completo(repo):
    _mudar(repo, "backend/app/a.py")
    repo.git("switch", "--quiet", "-c", "outra", repo.main)
    fora = _mudar(repo, "backend/app/fora.py")
    repo.git("switch", "--quiet", "d-999-pr")

    decisao = repo.decidir(GUIA_GATE_BASE=fora)

    assert decisao.modo == "completo"
    assert "GUIA_GATE_BASE" in decisao.motivo


def test_guia_gate_mode_full_roda_completo_mesmo_com_base(repo):
    head = _mudar(repo, "backend/app/a.py")
    repo.passou(head)
    _mudar(repo, "backend/app/b.py")

    decisao = repo.decidir(GUIA_GATE_MODE="full")

    assert decisao.modo == "completo"
    assert "GUIA_GATE_MODE=full" in decisao.motivo


def test_guia_gate_mode_desconhecido_roda_completo(repo):
    head = _mudar(repo, "backend/app/a.py")
    repo.passou(head)
    _mudar(repo, "backend/app/b.py")

    decisao = repo.decidir(GUIA_GATE_MODE="rapido")

    assert decisao.modo == "completo"
    assert "rapido" in decisao.motivo


def test_arvore_suja_roda_completo(repo):
    """O diff base..HEAD não vê o que não foi commitado."""
    head = _mudar(repo, "backend/app/a.py")
    repo.passou(head)
    _mudar(repo, "backend/app/b.py")
    repo.escrever("backend/app/b.py", "x = 2\n")

    decisao = repo.decidir()

    assert decisao.modo == "completo"
    assert "commitad" in decisao.motivo


def test_delta_grande_roda_completo_com_o_motivo_do_classificador(repo):
    head = _mudar(repo, "backend/app/a.py")
    repo.passou(head)
    _mudar(repo, "backend/requirements.txt", "fastapi==1.0\n")

    decisao = repo.decidir()

    assert decisao.modo == "completo"
    assert "backend/requirements.txt" in decisao.motivo


def test_sem_repositorio_git_decide_completo_sem_chamar_o_git(tmp_path, monkeypatch):
    """Os testes do portão (D-1078) trocam o `subprocess.run` por dublê: nenhum git ali."""

    def proibido(*args, **kwargs):
        raise AssertionError("chamou o git sem repositório")

    monkeypatch.setattr(delta.subprocess, "run", proibido)

    decisao = delta.decidir_modo(tmp_path, {})

    assert decisao.modo == "completo"


# --- o que o delta roda ------------------------------------------------------------


def _arvore_python(raiz: Path) -> None:
    arquivos = {
        "backend/app/__init__.py": "",
        "backend/app/domain/__init__.py": "",
        "backend/app/domain/regra.py": "LIMITE = 1\n",
        "backend/app/services/__init__.py": "",
        "backend/app/services/caso.py": "from app.domain.regra import LIMITE\n",
        "backend/app/services/vizinho.py": "from . import caso\n",
        "backend/app/services/solto.py": "X = 1\n",
        "backend/tests/__init__.py": "",
        "backend/tests/services/__init__.py": "",
        "backend/tests/services/test_caso.py": "from app.services import caso\n",
        "backend/tests/services/test_vizinho.py": "import app.services.vizinho\n",
        "backend/tests/services/test_solto.py": "from app.services.solto import X\n",
        "backend/tests/apoio.py": "from app.domain import regra\n",
        "backend/tests/services/test_usa_apoio.py": "from tests.apoio import regra\n",
        "backend/tests/sub/__init__.py": "",
        "backend/tests/sub/conftest.py": "from app.domain.regra import LIMITE\n",
        "backend/tests/sub/test_fixture.py": "def test_x(): pass\n",
        "backend/tests/outra/__init__.py": "",
        "backend/tests/outra/conftest.py": "from app.services.caso import LIMITE\n",
        "backend/tests/outra/test_sem_import.py": "def test_y(): pass\n",
    }
    for caminho, texto in arquivos.items():
        (raiz / caminho).parent.mkdir(parents=True, exist_ok=True)
        (raiz / caminho).write_text(texto, encoding="utf-8")


def test_seleciona_quem_importa_o_tocado_inclusive_por_tabela_e_por_conftest(tmp_path):
    """O conftest da `sub` importa a regra direto: a pasta inteira entra. O da `outra`
    importa o caso, que importa a regra: por tabela, não entra."""
    _arvore_python(tmp_path)

    testes = delta.selecionar_testes_python(tmp_path, ["backend/app/domain/regra.py"])

    assert testes == [
        "tests/services/test_caso.py",
        "tests/services/test_usa_apoio.py",
        "tests/services/test_vizinho.py",
        "tests/sub/test_fixture.py",
    ]


def test_conftest_que_importa_o_tocado_direto_leva_a_pasta(tmp_path):
    _arvore_python(tmp_path)

    testes = delta.selecionar_testes_python(tmp_path, ["backend/app/services/caso.py"])

    assert testes == [
        "tests/outra/test_sem_import.py",
        "tests/services/test_caso.py",
        "tests/services/test_vizinho.py",
    ]


def test_seleciona_o_proprio_teste_tocado(tmp_path):
    _arvore_python(tmp_path)

    testes = delta.selecionar_testes_python(tmp_path, ["backend/tests/services/test_solto.py"])

    assert testes == ["tests/services/test_solto.py"]


def test_pacote_tocado_alcanca_tudo_que_mora_nele(tmp_path):
    _arvore_python(tmp_path)

    testes = delta.selecionar_testes_python(tmp_path, ["backend/app/services/__init__.py"])

    assert testes == [
        "tests/outra/test_sem_import.py",  # o conftest dela importa app.services.caso
        "tests/services/test_caso.py",
        "tests/services/test_solto.py",
        "tests/services/test_vizinho.py",
    ]


@pytest.fixture
def raiz_com_venv(repo, monkeypatch):
    scripts = repo.pasta / "backend" / ".venv" / "Scripts"
    scripts.mkdir(parents=True)
    (scripts / "python.exe").write_text("")
    repo.escrever(".gitignore", ".guia/\nbackend/.venv/\n")
    _arvore_python(repo.pasta)
    repo.escrever("backend/tests/test_tamanho_de_arquivo_d771.py", "def test_t(): pass\n")
    repo.escrever(
        "frontend/src/shared/qualidade/__tests__/tamanhoDeFuncao.test.ts", "test('t', () => {})\n"
    )
    repo.escrever("frontend/src/shared/qualidade/__tests__/caixaAlta.test.ts", "")
    repo.escrever("frontend/src/features/Tela.tsx", "export {}\n")
    head = repo.commit("arvore")
    repo.passou(head)
    monkeypatch.setattr(portao.shutil, "which", lambda nome: f"C:/node/{nome}.cmd")
    return repo


_POPEN_DE_VERDADE = subprocess.Popen


class PopenFalso:
    """Registra cada passo; o git da decisão (`subprocess.run` usa o Popen) roda de verdade."""

    def __init__(self):
        self.comandos: list[tuple[str, list[str]]] = []

    def __call__(self, comando, **kwargs):
        if Path(comando[0]).stem == "git":
            return _POPEN_DE_VERDADE(comando, **kwargs)
        self.comandos.append((Path(kwargs["cwd"]).name, [Path(comando[0]).stem, *comando[1:]]))
        processo = subprocess.CompletedProcess(comando, 0)
        processo.wait = lambda timeout=None: 0
        processo.pid = 1
        return processo


def _rodar(repo: Repo, monkeypatch, capsys) -> tuple[int, list, str]:
    popen = PopenFalso()
    monkeypatch.setattr(portao.subprocess, "Popen", popen)
    codigo = portao.rodar_portao(repo.pasta, repo.ambiente)
    return codigo, popen.comandos, capsys.readouterr().out


def test_delta_so_do_backend_roda_lint_varredura_e_quem_importa(raiz_com_venv, monkeypatch, capsys):
    repo = raiz_com_venv
    _mudar(repo, "backend/app/domain/regra.py", "LIMITE = 2\n")

    codigo, comandos, saida = _rodar(repo, monkeypatch, capsys)

    assert codigo == 0
    assert "Portão DELTA" in saida
    assert [c[1][:3] for c in comandos[:3]] == [
        ["ruff", "check", "."],
        ["ruff", "format", "--check"],
        ["lint-imports"],
    ]
    pasta, chamada = comandos[3]
    assert pasta == "backend" and chamada[:6] == [
        "python",
        "-m",
        "pytest",
        "-m",
        "not integration",
        "-n",
    ]
    assert "tests/test_tamanho_de_arquivo_d771.py" in chamada, "a camada de varredura roda sempre"
    assert "tests/services/test_caso.py" in chamada
    assert "tests/services/test_solto.py" not in chamada
    assert comandos[4] == (
        "frontend",
        ["npx", "vitest", "run", "src/shared/qualidade/__tests__/tamanhoDeFuncao.test.ts"],
    )
    assert len(comandos) == 5, "sem lint, tsc e build do frontend, que não foi tocado"


def test_delta_so_do_frontend_roda_lint_tsc_e_vitest_related(raiz_com_venv, monkeypatch, capsys):
    repo = raiz_com_venv
    _mudar(repo, "frontend/src/features/Tela.tsx", "export const a = 1\n")

    codigo, comandos, saida = _rodar(repo, monkeypatch, capsys)

    assert codigo == 0
    nomes = [" ".join(c[1][:3]) for c in comandos]
    assert "ruff check ." not in nomes and "lint-imports" not in nomes
    assert nomes[1:4] == ["npm run lint", "npx tsc --noEmit", "npx vitest related"]
    related = comandos[3][1]
    assert "--run" in related and "src/features/Tela.tsx" in related
    assert "src/shared/qualidade/__tests__/caixaAlta.test.ts" in related, "catracas de design"
    assert not any("build" in c[1] for c in comandos)


def test_delta_reprovado_sai_com_o_codigo_do_passo(raiz_com_venv, monkeypatch, capsys):
    repo = raiz_com_venv
    _mudar(repo, "backend/app/domain/regra.py", "LIMITE = 2\n")
    popen = PopenFalso()

    def reprova_o_lint_imports(comando, **kwargs):
        processo = popen(comando, **kwargs)
        if Path(comando[0]).stem == "lint-imports":
            processo.wait = lambda timeout=None: 3
        return processo

    monkeypatch.setattr(portao.subprocess, "Popen", reprova_o_lint_imports)

    assert portao.rodar_portao(repo.pasta, repo.ambiente) == 3
    assert "REPROVADO no passo 3/5 (backend): lint-imports" in capsys.readouterr().out


def test_completo_anuncia_o_motivo_e_roda_os_oito_passos(raiz_com_venv, monkeypatch, capsys):
    repo = raiz_com_venv
    _mudar(repo, "backend/pyproject.toml", "[tool]\n")

    codigo, comandos, saida = _rodar(repo, monkeypatch, capsys)

    assert codigo == 0
    assert "Portão COMPLETO" in saida and "backend/pyproject.toml" in saida
    assert len(comandos) == 8
    assert comandos[-1][1] == ["npm", "run", "build"]
