"""Servidor que um checkout sobe, o mesmo checkout derruba (D-1297).

Pedido → teste:
- registrar o PID ao subir → `test_subir_registra_*`;
- `stop-dev` encerra só processos do projeto, pelo caminho na linha de comando
  → `test_pertence_*`, `test_supervisor_*`, `test_alvo_*`, `test_varrer_*`;
- nenhuma porta do worktree fica escutando → `test_parar_*` (processos e portas
  de verdade, num checkout de mentira em pasta temporária);
- PID reaproveitado não é encerrado → `test_pid_reaproveitado_*`.
"""

import importlib.util
import json
import socket
import subprocess
import sys
import time
from pathlib import Path

import psutil
import pytest

_SCRIPT = Path(__file__).resolve().parents[2] / "bin" / "servidores.py"
_spec = importlib.util.spec_from_file_location("servidores", _SCRIPT)
servidores = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(servidores)

PROD = r"C:\PRD\gerador-cortes"
DEV = r"C:\DEV\gerador-cortes"
WORKTREE = r"C:\DEV\gerador-cortes-worktrees\d-1297-x"


# --- quem é deste checkout --------------------------------------------------


@pytest.mark.parametrize(
    "linha",
    [
        rf'"{DEV}\backend\.venv\Scripts\python.exe" -m uvicorn app.main:app --app-dir "{DEV}\backend"',
        rf"node {DEV}\video-renderer\native_worker.js",
        r"node c:/dev/GERADOR-CORTES/frontend/node_modules/vite/bin/vite.js --port 4300",
        rf'python "{DEV}"',
        rf"python {DEV}",
    ],
)
def test_pertence_ao_checkout(linha):
    assert servidores.pertence_ao_checkout(linha, DEV)


@pytest.mark.parametrize(
    "linha",
    [
        # O worktree começa com o mesmo texto do DEV: a fronteira da pasta separa.
        rf"node {WORKTREE}\frontend\node_modules\vite\bin\vite.js --port 4391",
        rf"python {PROD}\bin\frontend_prd.py servir --porta 4300",
        r"node C:\Users\paulo\BolsoFundo\server.js",
        "node vite --port 4300",
    ],
)
def test_nao_pertence_ao_checkout(linha):
    assert not servidores.pertence_ao_checkout(linha, DEV)


def test_supervisor_e_quem_roda_o_dev_ps1_deste_checkout():
    assert servidores.e_supervisor(
        rf'powershell -NoProfile -ExecutionPolicy Bypass -File "{DEV}\dev.ps1" -Silent', DEV
    )
    assert servidores.e_supervisor(rf"pwsh -File {DEV}\studio.ps1", DEV)


@pytest.mark.parametrize(
    "linha",
    [
        rf"powershell -File {WORKTREE}\dev.ps1",  # outro checkout
        rf"powershell -File {DEV}\stop-dev.ps1",  # não é supervisor
        rf"powershell -Command Get-Content {DEV}\dev.ps1",  # só lê o arquivo
    ],
)
def test_supervisor_nao_e_quem_so_cita_o_arquivo(linha):
    assert not servidores.e_supervisor(linha, DEV)


@pytest.mark.parametrize(
    "nome,linha,alvo",
    [
        ("node.exe", rf"node {DEV}\video-renderer\native_worker.js", True),
        ("python3.13", rf"python {DEV}/bin/frontend_prd.py servir", True),
        ("ffmpeg.exe", rf"ffmpeg -i {DEV}\instance\x.mp4", True),
        ("node.exe", rf"node {WORKTREE}\x.js", False),
        ("node.exe", "node C:\\outro\\app.js", False),
        # Editor aberto no checkout tem o caminho, mas não é do projeto.
        ("Code.exe", rf"Code.exe {DEV}", False),
        ("powershell.exe", rf"powershell -File {DEV}\dev.ps1", True),
        ("powershell.exe", rf"powershell -NoExit -Command cd {DEV}", False),
    ],
)
def test_alvo_da_varredura(nome, linha, alvo):
    assert servidores.alvo_da_varredura(nome, linha, DEV) is alvo


# --- o registro -------------------------------------------------------------


def test_registro_le_o_json_do_powershell_com_bom(tmp_path):
    entrada = {"pid": 123, "criado": 1.5, "nome": "backend", "porta": 8000}
    (tmp_path / "123.json").write_text(json.dumps(entrada), encoding="utf-8-sig")
    (tmp_path / "quebrado.json").write_text("{", encoding="utf-8")
    (tmp_path / "sem-pid.json").write_text("{}", encoding="utf-8")
    assert [dados for _, dados in servidores.ler_registro(tmp_path)] == [entrada]


def test_registro_de_pasta_que_nao_existe_e_vazio(tmp_path):
    assert servidores.ler_registro(tmp_path / "nada") == []


# --- processos e portas de verdade --------------------------------------------


def _porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _servidor_http(pasta: Path, porta: int) -> list[str]:
    """Um servidor que cita a pasta na linha de comando, como os do app."""
    argumentos = f"-m http.server {porta} --bind 127.0.0.1 --directory".split()
    return [sys.executable, *argumentos, str(pasta)]


@pytest.fixture
def checkout(tmp_path):
    """Um checkout de mentira e o registro dele; encerra o que sobrar."""
    raiz = tmp_path / "gerador-cortes"
    raiz.mkdir()
    yield raiz
    for processo in psutil.process_iter():
        try:
            if servidores.pertence_ao_checkout(" ".join(processo.cmdline()), raiz):
                processo.kill()
        except psutil.Error:
            pass


def _registro(checkout: Path) -> Path:
    return checkout / ".guia" / "servidores"


def test_subir_registra_e_parar_solta_a_porta(checkout, capsys):
    porta = _porta_livre()
    pasta = _registro(checkout)
    assert servidores.subir("http", porta, _servidor_http(checkout, porta), pasta, 20) == 0
    assert servidores.escutando(porta)
    ((arquivo, entrada),) = servidores.ler_registro(pasta)
    assert entrada["porta"] == porta
    assert entrada["nome"] == "http"
    # O log fica onde o registro diz, com o nome decidido antes de lançar: no
    # Windows o arquivo aberto pelo filho não pode ser renomeado (WinError 32).
    assert Path(entrada["log"]).parent == pasta
    assert Path(entrada["log"]).is_file()

    assert servidores.parar(checkout, pasta, com_varredura=False) == 0
    assert not servidores.escutando(porta)
    assert not arquivo.exists()
    assert "Nenhuma porta deste checkout" in capsys.readouterr().out


def test_subir_recusa_porta_ocupada(checkout):
    with socket.socket() as ocupante:
        ocupante.bind(("127.0.0.1", 0))
        ocupante.listen()
        porta = ocupante.getsockname()[1]
        pasta = _registro(checkout)
        assert servidores.subir("http", porta, _servidor_http(checkout, porta), pasta, 5) == 1
        assert servidores.ler_registro(pasta) == []


def test_subir_avisa_quando_o_servidor_morre_antes_da_porta(checkout, capsys):
    comando = [sys.executable, "-c", "raise SystemExit(7)", str(checkout)]
    assert servidores.subir("quebra", _porta_livre(), comando, _registro(checkout), 10) == 1
    assert "código 7" in capsys.readouterr().err


def test_parar_acusa_porta_do_checkout_que_ficou_escutando(checkout, capsys):
    # Lançado sem registro e parado sem varredura: a prova das portas o acha.
    porta = _porta_livre()
    filho = subprocess.Popen(_servidor_http(checkout, porta))
    try:
        _esperar(lambda: servidores.escutando(porta))
        assert servidores.parar(checkout, _registro(checkout), com_varredura=False) == 1
        assert f"AINDA ESCUTA: porta {porta}" in capsys.readouterr().out
    finally:
        filho.kill()
        filho.wait(timeout=10)


def test_parar_com_varredura_encerra_o_que_nao_foi_registrado(checkout):
    porta = _porta_livre()
    filho = subprocess.Popen(_servidor_http(checkout, porta))
    _esperar(lambda: servidores.escutando(porta))
    assert servidores.parar(checkout, _registro(checkout), com_varredura=True) == 0
    assert filho.wait(timeout=10) is not None
    assert not servidores.escutando(porta)


def test_varrer_nao_toca_o_checkout_vizinho(checkout):
    # `gerador-cortes-worktrees` começa com o nome do checkout.
    vizinho = checkout.parent / f"{checkout.name}-worktrees" / "d-1"
    vizinho.mkdir(parents=True)
    dorme = [sys.executable, "-c", "import time; time.sleep(60)"]
    nosso = subprocess.Popen([*dorme, str(checkout / "x")])
    alheio = subprocess.Popen([*dorme, str(vizinho / "x")])
    try:
        servidores.varrer(checkout)
        assert nosso.wait(timeout=10) is not None
        assert alheio.poll() is None
    finally:
        alheio.kill()
        alheio.wait(timeout=10)


def test_varrer_poupa_a_si_mesmo_e_quem_chamou(monkeypatch):
    monkeypatch.setattr(servidores, "alvo_da_varredura", lambda *_a: True)
    eu = psutil.Process()
    assert servidores.varrer(Path("/qualquer"), [eu, *eu.parents()]) == []


def test_pid_reaproveitado_nao_e_encerrado(checkout):
    filho = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        pasta = _registro(checkout)
        servidores.registrar(psutil.Process(filho.pid), "antigo", None, "x", pasta)
        arquivo = pasta / f"{filho.pid}.json"
        entrada = json.loads(arquivo.read_text(encoding="utf-8"))
        entrada["criado"] -= 3600  # o registrado nasceu uma hora antes deste PID
        arquivo.write_text(json.dumps(entrada), encoding="utf-8")

        (relato,) = servidores.parar_registrados(pasta)
        assert "outro programa" in relato
        assert filho.poll() is None
        assert not arquivo.exists()
    finally:
        filho.kill()
        filho.wait(timeout=10)


def test_entrada_de_processo_que_ja_saiu_e_limpa(checkout):
    filho = subprocess.Popen([sys.executable, "-c", "pass"])
    pasta = _registro(checkout)
    servidores.registrar(psutil.Process(filho.pid), "breve", None, "x", pasta)
    filho.wait(timeout=10)
    (relato,) = servidores.parar_registrados(pasta)
    assert "já tinha saído" in relato
    assert servidores.ler_registro(pasta) == []


def test_main_subir_aceita_o_comando_depois_do_traco_duplo(monkeypatch):
    chamadas = []
    monkeypatch.setattr(servidores, "subir", lambda *a: chamadas.append(a) or 0)
    servidores.main("subir --nome vite --porta 4391 -- npm run dev -- --port 4391".split())
    ((nome, porta, comando, _pasta, _espera),) = chamadas
    assert (nome, porta) == ("vite", 4391)
    assert comando == ["npm", "run", "dev", "--", "--port", "4391"]


def _esperar(condicao, limite_s: float = 20) -> None:
    fim = time.monotonic() + limite_s
    while time.monotonic() < fim:
        if condicao():
            return
        time.sleep(0.1)
    raise AssertionError("a condição não veio a tempo")
