"""O `.bat` do bruto de verdade: a parte que falha e o job refeito na mesma pasta.

Só no Windows, onde o bruto roda (ADR-0008); é o job Windows do CI que o exercita. Cada
caso roda também com uma parte ajustada à mão (RN-64), que troca o comando do trecho.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from app.infrastructure.render.bruto_pipeline import (
    BrutoPipeline,
    RemendoDaWebcam,
    build_bruto_pipeline,
)
from app.infrastructure.render.imagem_adiantada import ImagemAdiantada

pytestmark = [
    pytest.mark.skipif(sys.platform != "win32", reason="o bruto roda num .bat"),
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg não está no PATH"),
    pytest.mark.integration,
]

TRECHOS = [(0.2, 1.7), (2.0, 2.5), (3.1, 3.9)]
COM_PARTE = RemendoDaWebcam(
    (100, 40, 40, 40), (0, 0, 0), ((ImagemAdiantada(0.5, 1.2, 300, None),), None, None)
)
REMENDOS = pytest.mark.parametrize("remendo", [None, COM_PARTE], ids=["simples", "por_parte"])


@pytest.fixture(scope="module")
def fonte(tmp_path_factory) -> Path:
    video = tmp_path_factory.mktemp("Fonte com espaço & ação (1)") / "video.mkv"
    entradas = ["-f", "lavfi", "-i", "testsrc2=s=160x90:r=30", "-f", "lavfi", "-i", "sine"]
    subprocess.run(
        ["ffmpeg", "-v", "error", *entradas, "-t", "6", str(video)],
        stdin=subprocess.DEVNULL,
        check=True,
        timeout=60,
    )
    return video


def _montar(pasta: Path, fonte: Path, remendo: RemendoDaWebcam | None) -> BrutoPipeline:
    temporaria = pasta / "tmp_rerender_x"
    temporaria.mkdir(parents=True)
    pipeline = build_bruto_pipeline(
        fonte, pasta / "clip_raw_1.mkv", pasta, temporaria, TRECHOS, remendo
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


def _terminar(processo: subprocess.Popen) -> bytes:
    return processo.communicate(timeout=60)[1]


@REMENDOS
@pytest.mark.parametrize("trecho_ruim", [0, 2])
def test_trecho_que_falha_derruba_o_seu_bruto_e_nao_o_do_outro_corte(
    tmp_path, fonte, remendo, trecho_ruim
):
    ruim, bom = (_montar(tmp_path / nome, fonte, remendo) for nome in ("ruim", "bom"))
    (ruim.tmp_dir / f"part_{trecho_ruim:03d}.mkv").mkdir()  # o ffmpeg não abre a saída

    do_ruim, do_bom = _iniciar(ruim), _iniciar(bom)
    erro_do_ruim, erro_do_bom = _terminar(do_ruim), _terminar(do_bom)

    assert do_ruim.returncode != 0
    assert not (tmp_path / "ruim" / "clip_raw_1.mkv").exists()
    # O worker só devolve as últimas 40 linhas: a causa tem de estar nelas (D-641).
    fim = b"\n".join(erro_do_ruim.splitlines()[-40:])
    assert f"part_{trecho_ruim:03d}.mkv".encode() in fim
    assert do_bom.returncode == 0, erro_do_bom.decode(errors="replace")
    assert (tmp_path / "bom" / "clip_raw_1.mkv").stat().st_size > 1024


@REMENDOS
def test_o_bruto_refeito_nao_entrega_as_partes_velhas(tmp_path, fonte, remendo):
    """O worker que reinicia refaz o job na mesma pasta, com as partes da vez anterior."""
    pasta = tmp_path / "Live & ação (1)"
    pasta.mkdir()
    live = pasta / "live.mkv"
    shutil.copy(fonte, live)
    pipeline = _montar(pasta, live, remendo)
    bruto = pasta / "clip_raw_1.mkv"

    for _ in range(2):
        volta = _iniciar(pipeline)
        erro = _terminar(volta)
        assert volta.returncode == 0, erro.decode(errors="replace")
        assert bruto.stat().st_size > 1024
        bruto.unlink()

    live.unlink()  # agora todo trecho falha, e as partes inteiras continuam na pasta
    assert len(list(pipeline.tmp_dir.glob("part_*.mkv"))) == len(TRECHOS)
    sem_live = _iniciar(pipeline)
    _terminar(sem_live)
    assert sem_live.returncode != 0
    assert not bruto.exists()
