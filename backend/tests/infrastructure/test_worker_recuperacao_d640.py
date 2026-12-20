"""O worker começa limpo, sai limpo e avisa quando o canal muda (D-640).

Três buracos que só aparecem depois de um tropeço:

1. `ack_` órfão. O relógio do backend só começa a correr quando o `ack_`
   aparece; um `ack_` deixado por um worker que morreu no meio faz o próximo
   job herdar um cronômetro que já andou.
2. Processos filhos ao encerrar. Sem tratar o encerramento, ffmpeg e Chromium
   ficam comendo CPU depois que o app fecha.
3. Troca de canal. O `filaDir` nasce do canal ativo lido no boot. Trocar de
   canal com o app no ar deixa este worker olhando a fila do canal anterior —
   e os jobs novos ficam parados, sem uma linha explicando.

Honestidade sobre o alcance da correção (medido em 18/09/2026): no Windows, o
app encerra o worker com `Stop-Process -Force`, que NÃO entrega sinal — nenhum
handler roda nesse caminho. Quem cobre os órfãos ali é o próprio launcher, que
mata a árvore inteira, e a limpeza de `ack_` no boot. O handler vale para Ctrl+C
no terminal e para Linux/macOS.
"""

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

RENDERER = Path(__file__).resolve().parents[3] / "video-renderer"
WORKER = RENDERER / "native_worker.js"
pytestmark = [
    pytest.mark.skipif(shutil.which("node") is None, reason="node não está no PATH"),
    pytest.mark.integration,  # sobe o worker Node de verdade (D-751)
]


def _fonte() -> str:
    return WORKER.read_text(encoding="utf-8")


def _subir_worker(projetos: Path, saida: Path) -> subprocess.Popen:
    (projetos / "fila_remotion").mkdir(parents=True, exist_ok=True)
    return subprocess.Popen(
        ["node", str(WORKER)],
        cwd=str(RENDERER),
        env={**os.environ, "PROJETOS_DIR": str(projetos), "WORKER_LOG_LEVEL": "info"},
        stdout=saida.open("wb"),
        stderr=subprocess.STDOUT,
    )


def _encerrar(worker: subprocess.Popen) -> None:
    worker.terminate()
    try:
        worker.wait(timeout=15)
    except subprocess.TimeoutExpired:
        worker.kill()


PRAZO_DO_BOOT_S = 30  # folga para runner lento; só é gasto por inteiro quando o teste falha


def _esperar(condicao, worker: subprocess.Popen, saida: Path, o_que: str) -> None:
    """Espera `condicao()` com prazo, em vez de um `sleep` que aposta na velocidade do Node.

    Um `sleep(3)` fixo falhou no CI (20/12/2026) porque o Node de um runner lento
    ainda não tinha chegado ao boot do worker. Se o prazo estoura, a mensagem leva
    a saída do worker: é o que diz se ele nem subiu ou subiu e não fez o que devia.
    """
    limite = time.monotonic() + PRAZO_DO_BOOT_S
    while not condicao():
        if worker.poll() is not None or time.monotonic() > limite:
            situacao = (
                f"o worker saiu com código {worker.returncode}"
                if worker.poll() is not None
                else f"passaram {PRAZO_DO_BOOT_S}s"
            )
            texto = saida.read_text(encoding="utf-8", errors="replace")
            pytest.fail(f"{o_que}: {situacao}. Saída do worker:\n{texto}")
        time.sleep(0.1)


def test_ack_orfao_some_no_boot(tmp_path):
    """O resto de um worker que morreu no meio não pode enganar o próximo."""
    fila = tmp_path / "fila_remotion"
    fila.mkdir(parents=True)
    (fila / "ack_job-morto.json").write_text(
        json.dumps({"id": "job-morto", "started_at": 1}), encoding="utf-8"
    )

    saida = tmp_path / "saida.txt"
    worker = _subir_worker(tmp_path, saida)
    try:
        _esperar(
            lambda: not list(fila.glob("ack_*.json")),
            worker,
            saida,
            "o ack_ órfão sobreviveu ao boot",
        )
    finally:
        _encerrar(worker)


def test_troca_de_canal_vira_aviso_no_log(tmp_path):
    """Sem isto, a fila fica muda: os jobs do canal novo simplesmente não andam."""
    (tmp_path / "instance").mkdir()
    ponteiro = tmp_path / "instance" / "active-channel"
    ponteiro.write_text("canal-a", encoding="utf-8")
    renderer_falso = tmp_path / "video-renderer"
    renderer_falso.mkdir()
    for arquivo in RENDERER.glob("*.js"):
        shutil.copy2(arquivo, renderer_falso / arquivo.name)
    # D-732: o worker agora se compõe também dos módulos de worker/.
    shutil.copytree(RENDERER / "worker", renderer_falso / "worker")

    projetos = tmp_path / "projetos"
    fila = projetos / "fila_remotion"
    fila.mkdir(parents=True)
    # Sinal de boot: o worker lê o canal do boot ANTES de limpar os ack_ órfãos.
    # Quando este sumir, trocar o ponteiro já conta como troca "com o app no ar".
    sinal_de_boot = fila / "ack_sinal-de-boot.json"
    sinal_de_boot.write_text("{}", encoding="utf-8")
    saida = tmp_path / "saida.txt"
    worker = subprocess.Popen(
        ["node", str(renderer_falso / "native_worker.js")],
        cwd=str(renderer_falso),
        env={**os.environ, "PROJETOS_DIR": str(projetos), "WORKER_LOG_LEVEL": "info"},
        stdout=saida.open("wb"),
        stderr=subprocess.STDOUT,
    )
    try:
        _esperar(lambda: not sinal_de_boot.exists(), worker, saida, "o worker não terminou o boot")
        ponteiro.write_text("canal-b", encoding="utf-8")
        _esperar(
            lambda: "Canal ativo mudou" in saida.read_text(encoding="utf-8", errors="replace"),
            worker,
            saida,
            "a troca de canal não virou aviso",
        )
        # O vigia roda a cada 5 s: espera mais de um ciclo para provar que avisa só uma vez.
        time.sleep(6)
    finally:
        _encerrar(worker)

    texto = saida.read_text(encoding="utf-8", errors="replace")
    avisos = [linha for linha in texto.splitlines() if "Canal ativo mudou" in linha]

    assert len(avisos) == 1, f"esperava um aviso, houve {len(avisos)}"
    assert "feche e abra o app" in avisos[0]


def test_o_encerramento_mata_filhos_por_pid_e_limpa_o_ack():
    """Guarda do CÓDIGO: o encerramento não pode matar por nome de imagem.

    Matar `ffmpeg.exe` por nome derrubaria o render de PROD junto — é regra da
    casa. O `matarFilhos` já mata por PID; o encerramento reusa ele.
    """
    fonte = _fonte()
    corpo = fonte[fonte.index("function encerrarComCalma") :][:500]

    assert "matarFilhos(id)" in corpo
    assert "removerSeExistir(ackPath(id))" in corpo
    assert "/IM" not in corpo, "matar por nome de imagem é proibido"


def test_o_encerramento_esta_ligado_aos_sinais_e_a_saida():
    fonte = _fonte()

    for sinal in ("SIGINT", "SIGTERM"):
        assert sinal in fonte, f"{sinal} sem tratamento"
    assert 'process.on("exit"' in fonte
