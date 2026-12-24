"""O `.bat` das trilhas de verdade: saída igual, falha isolada e cancelamento.

Só no Windows, onde o bruto roda (ADR-0008); é o job Windows do CI que o exercita.
"""

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest
from app.infrastructure.render.bruto_pipeline import (
    BrutoPipeline,
    RemendoDaWebcam,
    build_bruto_pipeline,
)

pytestmark = [
    pytest.mark.skipif(sys.platform != "win32", reason="o bruto roda num .bat"),
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg não está no PATH"),
    pytest.mark.integration,
]

TRECHOS = [(0.2, 1.7), (2.0, 2.5), (3.1, 3.9), (4.0, 4.4), (5.03, 6.0)]
REMENDO = RemendoDaWebcam((100, 40, 40, 40), (120, 0, 120, 120, 0))


@pytest.fixture(scope="module")
def fonte(tmp_path_factory) -> Path:
    video = tmp_path_factory.mktemp("Fonte com espaço & ação (1)") / "video.mkv"
    entradas = ["-f", "lavfi", "-i", "testsrc2=s=160x90:r=30", "-f", "lavfi", "-i", "sine"]
    subprocess.run(
        ["ffmpeg", "-v", "error", *entradas, "-t", "8", str(video)],
        stdin=subprocess.DEVNULL,
        check=True,
        timeout=60,
    )
    return video


def _montar(pasta: Path, fonte: Path, trilhas: int, trechos=TRECHOS, remendo=None):
    temporaria = pasta / "tmp_rerender_x"
    temporaria.mkdir(parents=True)
    pipeline = build_bruto_pipeline(
        fonte, pasta / "clip_raw_1.mkv", pasta, temporaria, trechos, remendo, trilhas
    )
    for caminho, conteudo in pipeline.files.items():
        caminho.write_text(conteudo, encoding="utf-8")
    return pipeline


def _iniciar(pipeline: BrutoPipeline) -> subprocess.Popen:
    return subprocess.Popen(
        pipeline.cmd,
        cwd=pipeline.tmp_dir.parent,
        # Há shells que ligam esta variável, e com ela o `cmd` não acha o `.bat` na pasta.
        env={
            k: v for k, v in os.environ.items() if k.upper() != "NODEFAULTCURRENTDIRECTORYINEXEPATH"
        },
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )


def _md5_dos_pacotes(video: Path) -> bytes:
    """Um md5 por quadro de vídeo e por bloco de áudio, com o instante de cada um."""
    return subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(video), "-map", "0", "-f", "framemd5", "-"],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=True,
        timeout=60,
    ).stdout


@pytest.mark.parametrize("remendo", [None, REMENDO], ids=["simples", "webcam"])
def test_uma_duas_e_tres_trilhas_dao_o_mesmo_bruto(tmp_path, fonte, remendo):
    saidas = []
    for trilhas in (1, 2, 3):
        pasta = tmp_path / f"Live & ação ({trilhas})"
        processo = _iniciar(_montar(pasta, fonte, trilhas, remendo=remendo))
        _, erro = processo.communicate(timeout=60)
        assert processo.returncode == 0, erro.decode(errors="replace")
        saidas.append(_md5_dos_pacotes(pasta / "clip_raw_1.mkv"))

    assert saidas[0].count(b"\n") > 100
    assert saidas[1] == saidas[0]
    assert saidas[2] == saidas[0]


@pytest.mark.parametrize("trecho_ruim", [0, 1, 4])
def test_trecho_que_falha_derruba_o_seu_bruto_e_nao_o_do_outro_corte(tmp_path, fonte, trecho_ruim):
    ruim = _montar(tmp_path / "ruim", fonte, 2)
    bom = _montar(tmp_path / "bom", fonte, 2)
    (ruim.tmp_dir / f"part_{trecho_ruim:03d}.mkv").mkdir()  # o ffmpeg não abre a saída

    processos = [_iniciar(ruim), _iniciar(bom)]
    erros = [processo.communicate(timeout=60)[1] for processo in processos]

    assert processos[0].returncode != 0
    assert not (tmp_path / "ruim" / "clip_raw_1.mkv").exists()
    # O worker só devolve as últimas 40 linhas: a causa tem de estar nelas (D-641).
    fim = b"\n".join(erros[0].splitlines()[-40:])
    assert f"part_{trecho_ruim:03d}.mkv".encode() in fim
    assert processos[1].returncode == 0
    assert (tmp_path / "bom" / "clip_raw_1.mkv").stat().st_size > 1024


def test_cancelar_mata_o_ffmpeg_de_todas_as_trilhas(tmp_path, fonte):
    # A fonte longa dá tempo de cancelar com as duas trilhas no meio de um trecho.
    longa = tmp_path / "longa.mkv"
    entradas = ["-f", "lavfi", "-i", "testsrc2=s=1280x720:r=30", "-f", "lavfi", "-i", "sine"]
    subprocess.run(
        ["ffmpeg", "-v", "error", *entradas, "-t", "60", "-preset", "ultrafast", str(longa)],
        stdin=subprocess.DEVNULL,
        check=True,
        timeout=120,
    )
    trechos = [(float(i % 5), 59.0) for i in range(40)]
    pipeline = _montar(tmp_path / "corte", longa, 2, trechos)
    processo = _iniciar(pipeline)
    try:
        limite = time.monotonic() + 30
        while len(list(pipeline.tmp_dir.glob("part_*.mkv"))) < 2:
            assert time.monotonic() < limite, "as duas trilhas não começaram"
            time.sleep(0.05)
    finally:
        # Como o worker cancela: a árvore inteira, pelo PID (`worker/processos.js`).
        subprocess.run(
            ["taskkill", "/PID", str(processo.pid), "/T", "/F"], capture_output=True, timeout=30
        )
        processo.communicate(timeout=30)

    # Um ffmpeg vivo segura o arquivo dele: a pasta só some se todos morreram.
    limite = time.monotonic() + 10
    while pipeline.tmp_dir.exists() and time.monotonic() < limite:
        shutil.rmtree(pipeline.tmp_dir, ignore_errors=True)
        time.sleep(0.1)
    assert not pipeline.tmp_dir.exists(), "sobrou ffmpeg de alguma trilha"
    assert not (tmp_path / "corte" / "clip_raw_1.mkv").exists()
