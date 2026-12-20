"""O frontend da PROD sai do build, na mesma porta, sem o Vite (D-1304).

Pedido → teste:
- servir o build em vez do dev server → `test_servidor_*` (um servidor de
  verdade numa porta livre: rota da SPA, asset, pasta viva, 404);
- o mascote copiado DEPOIS do build continua aparecendo → `test_pasta_viva_*`;
- recompilar só quando o build ficou velho → `test_carimbo_*`, `test_compilar_*`;
- não servir nada fora das raízes → `test_nao_sai_da_raiz`.
"""

import importlib.util
import subprocess
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parents[2] / "bin" / "frontend_prd.py"
_spec = importlib.util.spec_from_file_location("frontend_prd", _SCRIPT)
frontend_prd = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(frontend_prd)


@pytest.fixture
def frontend(tmp_path: Path) -> Path:
    """Um frontend com build e pasta pública, e um segredo fora dos dois."""
    raiz = tmp_path / "frontend"
    dist = raiz / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>app</html>", encoding="utf-8")
    (dist / "assets" / "app-abc123.js").write_text("export{}", encoding="utf-8")
    (dist / "app-icon.ico").write_bytes(b"do-build")
    publico = raiz / "public"
    (publico / "mascote").mkdir(parents=True)
    (publico / "mascote" / "sapo_feliz.png").write_bytes(b"png-do-canal")
    (publico / "app-icon.ico").write_bytes(b"do-public")
    (tmp_path / "segredo.txt").write_text("não sai", encoding="utf-8")
    return raiz


def _escolher(caminho: str, frontend: Path) -> Path | None:
    return frontend_prd.escolher_resposta(caminho, frontend / "dist", frontend / "public")


# --- o que responde a cada pedido ------------------------------------------


def test_asset_do_build(frontend):
    assert _escolher("/assets/app-abc123.js", frontend) == (
        frontend / "dist" / "assets" / "app-abc123.js"
    )


def test_rota_da_spa_devolve_o_app(frontend):
    index = frontend / "dist" / "index.html"
    assert _escolher("/", frontend) == index
    assert _escolher("/projetos/abc?aba=cortes", frontend) == index


def test_arquivo_com_extensao_que_falta_e_404_e_nao_o_app(frontend):
    # Um .js que voltasse HTML quebraria a tela com erro enganoso.
    assert _escolher("/assets/sumiu-999.js", frontend) is None


def test_pasta_viva_serve_o_mascote_copiado_depois_do_build(frontend):
    assert _escolher("/mascote/sapo_feliz.png", frontend) == (
        frontend / "public" / "mascote" / "sapo_feliz.png"
    )


def test_pasta_viva_nao_passa_na_frente_do_build(frontend):
    assert _escolher("/app-icon.ico", frontend) == frontend / "dist" / "app-icon.ico"


@pytest.mark.parametrize(
    "caminho",
    ["/../segredo.txt", "/%2e%2e/segredo.txt", "/assets/..%2f..%2f..%2fsegredo.txt", "/C:/x.txt"],
)
def test_nao_sai_da_raiz(frontend, caminho):
    resposta = _escolher(caminho, frontend)
    assert resposta is None or resposta.name != "segredo.txt"


# --- cabeçalhos ---------------------------------------------------------------


def test_js_e_javascript_mesmo_com_registro_do_windows_errado(monkeypatch):
    # No Windows o mimetypes lê o registro; há máquina que diz text/plain.
    monkeypatch.setattr(
        frontend_prd.mimetypes, "guess_type", lambda *_a, **_k: ("text/plain", None)
    )
    assert frontend_prd.tipo_do_arquivo(Path("app.js")).startswith("text/javascript")
    assert frontend_prd.tipo_do_arquivo(Path("index.html")).startswith("text/html")
    assert frontend_prd.tipo_do_arquivo(Path("pose.png")) == "text/plain"


def test_cache_imutavel_so_nos_assets_com_hash(frontend):
    dist = frontend / "dist"
    assert "immutable" in frontend_prd.cache_do_arquivo(dist / "assets" / "app-abc123.js", dist)
    assert frontend_prd.cache_do_arquivo(dist / "index.html", dist) == "no-cache"
    mascote = frontend / "public" / "mascote" / "sapo_feliz.png"
    assert frontend_prd.cache_do_arquivo(mascote, dist) == "no-cache"


# --- o servidor de verdade -----------------------------------------------------


@pytest.fixture
def servidor(frontend):
    """O servidor numa porta livre, numa thread; devolve a URL base."""
    manipulador = frontend_prd.criar_manipulador(frontend / "dist", frontend / "public")
    http = frontend_prd.Servidor(("127.0.0.1", 0), manipulador)
    thread = threading.Thread(target=http.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{http.server_address[1]}"
    http.shutdown()
    http.server_close()


def _get(url: str, metodo: str = "GET"):
    with urllib.request.urlopen(urllib.request.Request(url, method=metodo), timeout=5) as r:
        return r.status, r.headers, r.read()


def test_servidor_entrega_o_app_numa_rota_da_spa(servidor):
    status, cabecalhos, corpo = _get(f"{servidor}/projetos/abc")
    assert status == 200
    assert cabecalhos["Content-Type"].startswith("text/html")
    assert cabecalhos["Cache-Control"] == "no-cache"
    assert corpo == b"<html>app</html>"


def test_servidor_entrega_asset_e_mascote(servidor):
    status, cabecalhos, corpo = _get(f"{servidor}/assets/app-abc123.js")
    assert (status, corpo) == (200, b"export{}")
    assert cabecalhos["Content-Type"].startswith("text/javascript")
    assert _get(f"{servidor}/mascote/sapo_feliz.png")[2] == b"png-do-canal"


def test_servidor_head_sem_corpo(servidor):
    status, cabecalhos, corpo = _get(f"{servidor}/", metodo="HEAD")
    assert status == 200
    assert cabecalhos["Content-Length"] == str(len(b"<html>app</html>"))
    assert corpo == b""


def test_servidor_404_para_asset_que_falta(servidor):
    with pytest.raises(urllib.error.HTTPError) as erro:
        _get(f"{servidor}/assets/sumiu.js")
    assert erro.value.code == 404


def test_servir_sem_build_recusa_com_mensagem(tmp_path, capsys):
    assert frontend_prd.servir(0, frontend=tmp_path) == 1
    assert "compilar" in capsys.readouterr().err


# --- quando compilar ---------------------------------------------------------


def _git_falso(cabeca="abc123\n", pendente=""):
    respostas = {"rev-parse": cabeca, "status": pendente}
    return lambda *args: respostas[args[0]]


def test_carimbo_muda_com_cada_entrada_do_build(frontend):
    publico = frontend / "public"
    base = frontend_prd.carimbo("http://localhost:8000/api", publico, _git_falso())
    outro_commit = frontend_prd.carimbo(
        "http://localhost:8000/api", publico, _git_falso(cabeca="def456\n")
    )
    edicao_local = frontend_prd.carimbo(
        "http://localhost:8000/api", publico, _git_falso(pendente=" M frontend/src/x.ts\n")
    )
    outra_api = frontend_prd.carimbo("http://localhost:8001/api", publico, _git_falso())
    assert len({base, outro_commit, edicao_local, outra_api}) == 4


def test_carimbo_muda_quando_o_mascote_liga(frontend):
    publico = frontend / "public"
    sem = frontend_prd.carimbo("u", publico, _git_falso())
    (publico / "mascote" / "sapo_pensativo.png").write_bytes(b"pose")
    assert frontend_prd.carimbo("u", publico, _git_falso()) != sem


def test_carimbo_sem_git_e_none(frontend):
    assert frontend_prd.carimbo("u", frontend / "public", lambda *a: None) is None


def test_precisa_compilar(frontend):
    dist = frontend / "dist"
    assert frontend_prd.precisa_compilar(dist, "c1") is True  # sem carimbo
    (dist / frontend_prd.ARQUIVO_DO_CARIMBO).write_text("c1", encoding="utf-8")
    assert frontend_prd.precisa_compilar(dist, "c1") is False
    assert frontend_prd.precisa_compilar(dist, "c2") is True
    assert frontend_prd.precisa_compilar(dist, None) is True
    (dist / "index.html").unlink()
    assert frontend_prd.precisa_compilar(dist, "c1") is True


class Rodar:
    """Dublê do subprocess.run: guarda as chamadas e devolve o código pedido."""

    def __init__(self, codigo=0, estoura=False):
        self.codigo, self.estoura, self.chamadas = codigo, estoura, []

    def __call__(self, comando, **kwargs):
        self.chamadas.append((comando, kwargs))
        if self.estoura:
            raise subprocess.TimeoutExpired(comando, kwargs["timeout"])
        return subprocess.CompletedProcess(comando, self.codigo)


def test_compilar_em_dia_nao_roda_o_build(frontend):
    rodar = Rodar()
    atual = frontend_prd.carimbo("u", frontend / "public", _git_falso())
    (frontend / "dist" / frontend_prd.ARQUIVO_DO_CARIMBO).write_text(atual, encoding="utf-8")
    assert frontend_prd.compilar("u", frontend=frontend, git=_git_falso(), rodar=rodar) == 0
    assert rodar.chamadas == []


def test_compilar_velho_roda_vite_build_com_a_api_e_grava_o_carimbo(frontend):
    rodar = Rodar()
    api = "http://localhost:8000/api"
    assert frontend_prd.compilar(api, frontend=frontend, git=_git_falso(), rodar=rodar) == 0
    ((comando, kwargs),) = rodar.chamadas
    assert comando[1:] == [str(frontend / "node_modules" / "vite" / "bin" / "vite.js"), "build"]
    assert "tsc" not in " ".join(comando)
    assert kwargs["env"]["VITE_API_URL"] == api
    assert kwargs["timeout"] > 0
    assert kwargs["cwd"] == frontend
    assert "shell" not in kwargs
    carimbo = (frontend / "dist" / frontend_prd.ARQUIVO_DO_CARIMBO).read_text(encoding="utf-8")
    assert carimbo == frontend_prd.carimbo(api, frontend / "public", _git_falso())


def test_compilar_forcado_roda_mesmo_em_dia(frontend):
    rodar = Rodar()
    atual = frontend_prd.carimbo("u", frontend / "public", _git_falso())
    (frontend / "dist" / frontend_prd.ARQUIVO_DO_CARIMBO).write_text(atual, encoding="utf-8")
    frontend_prd.compilar("u", forcar=True, frontend=frontend, git=_git_falso(), rodar=rodar)
    assert len(rodar.chamadas) == 1


@pytest.mark.parametrize("rodar,codigo", [(Rodar(codigo=3), 3), (Rodar(estoura=True), 1)])
def test_build_que_falha_nao_grava_carimbo(frontend, rodar, codigo):
    assert frontend_prd.compilar("u", frontend=frontend, git=_git_falso(), rodar=rodar) == codigo
    assert not (frontend / "dist" / frontend_prd.ARQUIVO_DO_CARIMBO).exists()
