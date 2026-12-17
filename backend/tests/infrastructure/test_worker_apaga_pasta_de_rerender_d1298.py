"""O worker apaga a `tmp_rerender_*` do bruto quando o job acaba, acabe como acabar (D-1298).

Cada geração do bruto cria uma pasta com os pedaços do vídeo, e nada a apagava:
14 pastas órfãs, 3,4 GB, até 16/12/2026. O backend desiste de esperar aos 10 min
com o ffmpeg ainda cortando; só o worker sabe quando o processo terminou.

Sobe o worker de verdade. O job é um Python que segura um pedaço aberto dentro da
pasta, como o ffmpeg faz: no Windows, é isso que impediria a remoção antes da hora.
"""

import json
import os
import shutil
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

import pytest

RENDERER = Path(__file__).resolve().parents[3] / "video-renderer"
pytestmark = [
    pytest.mark.skipif(shutil.which("node") is None, reason="node não está no PATH"),
    pytest.mark.integration,  # sobe o worker Node de verdade (D-751)
]

_PRAZO_SEG = 20.0
_SEGURA_UM_PEDACO = (
    "import os, sys, time\n"
    "pedaco = open(sys.argv[1], 'wb')\n"
    "pedaco.write(b'x' * 1024)\n"
    "pedaco.flush()\n"
    "open(sys.argv[2], 'w').write(str(os.getpid()))\n"
    "time.sleep(60)\n"
)


def _ate(condicao: Callable[[], bool], motivo: str) -> None:
    limite = time.time() + _PRAZO_SEG
    while time.time() < limite:
        if condicao():
            return
        time.sleep(0.05)
    raise AssertionError(motivo)


class Bancada:
    def __init__(self, projetos: Path):
        self.projetos = projetos
        self.fila = projetos / "fila_remotion"

    def corte(self, corte_id: str) -> tuple[Path, Path]:
        """A pasta do corte e a `tmp_rerender_*` que o backend teria criado."""
        corte_dir = self.projetos / "p1" / "cortes" / corte_id
        pasta = corte_dir / f"tmp_rerender_{corte_id}_bruto_9teyoqyi"
        pasta.mkdir(parents=True)
        (pasta / "part_000.mkv").write_bytes(b"x" * 1024)
        return corte_dir, pasta

    def pedir(self, corte_id: str, corte_dir: Path, cmd: list[str]) -> None:
        pedido = {"v": 1, "id": f"{corte_id}_bruto", "cwd": str(corte_dir), "cmd": cmd}
        temporario = self.fila / f"{corte_id}.tmp"
        temporario.write_text(json.dumps(pedido), encoding="utf-8")
        temporario.replace(self.fila / f"req_{corte_id}_bruto.json")

    def pedir_que_segura(self, corte_id: str, corte_dir: Path, pasta: Path) -> int:
        """Deixa um job no meio, com um pedaço aberto; devolve o PID dele."""
        pid = corte_dir / "pid.txt"
        pedaco = pasta / "part_001.mkv"
        cmd = [sys.executable, "-c", _SEGURA_UM_PEDACO, str(pedaco), str(pid)]
        self.pedir(corte_id, corte_dir, cmd)
        _ate(lambda: pid.exists() and pid.read_text() != "", "o job não começou")
        return int(pid.read_text())

    def resposta(self, corte_id: str) -> dict:
        arquivo = self.fila / f"res_{corte_id}_bruto.json"
        _ate(arquivo.exists, "o worker não respondeu")
        return json.loads(arquivo.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def bancada(tmp_path_factory):
    projetos = tmp_path_factory.mktemp("projetos")
    (projetos / "fila_remotion").mkdir()
    worker = subprocess.Popen(
        ["node", str(RENDERER / "native_worker.js")],
        cwd=str(RENDERER),
        env={**os.environ, "PROJETOS_DIR": str(projetos), "WORKER_LOG_LEVEL": "info"},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
    )
    try:
        yield Bancada(projetos)
    finally:
        worker.terminate()
        try:
            worker.wait(timeout=15)
        except subprocess.TimeoutExpired:
            worker.kill()


@pytest.mark.parametrize(
    ("corte_id", "saida", "status"), [("ok", 0, "sucesso"), ("ruim", 1, "erro")]
)
def test_terminado_o_job_a_pasta_some(bancada, corte_id, saida, status):
    corte_dir, pasta = bancada.corte(corte_id)

    bancada.pedir(corte_id, corte_dir, [sys.executable, "-c", f"import sys; sys.exit({saida})"])

    assert bancada.resposta(corte_id)["status"] == status
    _ate(lambda: not pasta.exists(), "a pasta sobreviveu ao fim do job")


def test_processo_morto_no_meio_nao_deixa_a_pasta(bancada):
    corte_dir, pasta = bancada.corte("morto")
    pid = bancada.pedir_que_segura("morto", corte_dir, pasta)
    assert pasta.exists(), "a pasta de um job em andamento não pode sair"

    os.kill(pid, signal.SIGTERM)

    assert bancada.resposta("morto")["status"] == "erro"
    _ate(lambda: not pasta.exists(), "a pasta sobreviveu ao processo morto")


def test_job_cancelado_nao_deixa_a_pasta(bancada):
    corte_dir, pasta = bancada.corte("cancelado")
    bancada.pedir_que_segura("cancelado", corte_dir, pasta)

    (bancada.fila / "cancel_cancelado_bruto.json").write_text("{}", encoding="utf-8")

    assert bancada.resposta("cancelado")["status"] == "cancelado"
    _ate(lambda: not pasta.exists(), "a pasta sobreviveu ao cancelamento")


def test_comando_que_nem_inicia_nao_deixa_a_pasta(bancada):
    corte_dir, pasta = bancada.corte("sem-exe")

    bancada.pedir("sem-exe", corte_dir, ["programa-que-nao-existe-d1298"])

    assert bancada.resposta("sem-exe")["status"] == "erro"
    _ate(lambda: not pasta.exists(), "a pasta sobreviveu à falha do comando")


def test_so_sai_a_pasta_do_proprio_job(bancada):
    corte_dir, pasta = bancada.corte("vizinho")
    ficam = [
        "upload_ready/video.mp4",
        "clip_raw_1.mkv",
        "shorts/short_1.mp4",
        "overlays/overlay_1.mov",
        "thumbnail.png",
        "tmp_rerender_outro_bruto_ab12cd34/part_000.mkv",
    ]
    for nome in ficam:
        (corte_dir / nome).parent.mkdir(exist_ok=True)
        (corte_dir / nome).write_bytes(b"x")

    bancada.pedir("vizinho", corte_dir, [sys.executable, "-c", "print('ok')"])

    _ate(lambda: not pasta.exists(), "a pasta do job sobreviveu")
    assert [nome for nome in ficam if not (corte_dir / nome).exists()] == []
