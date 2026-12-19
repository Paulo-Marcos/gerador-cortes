"""O `clip_raw` só aparece inteiro: o bruto é montado na temporária e renomeado (D-1300).

Cancelar passou a matar o ffmpeg. Morto durante o concat, ele deixaria meio vídeo com o
nome do bruto pronto, e o editor, o render e o "já gerou bruto" acham o bruto pelo nome.
Roda o `.bat` de verdade, com ffmpeg.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from app.infrastructure.render.bruto_pipeline import BrutoPipeline, build_bruto_pipeline

pytestmark = [
    pytest.mark.skipif(sys.platform != "win32", reason="o bruto roda num .bat"),
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg não está no PATH"),
    pytest.mark.integration,
]


@pytest.fixture
def corte_dir(tmp_path) -> Path:
    pasta = tmp_path / "Live com espaço & ação"
    (pasta / "tmp_rerender_c1_bruto_x").mkdir(parents=True)
    fonte = ["-f", "lavfi", "-i", "testsrc=s=160x90:r=30", "-f", "lavfi", "-i", "sine"]
    subprocess.run(
        ["ffmpeg", "-v", "error", *fonte, "-t", "4", str(pasta / "video.mkv")],
        stdin=subprocess.DEVNULL,
        check=True,
        timeout=60,
    )
    return pasta


def _montar(corte_dir: Path) -> BrutoPipeline:
    pipeline = build_bruto_pipeline(
        video_path=corte_dir / "video.mkv",
        out_path=corte_dir / "clip_raw_1.mkv",
        work_dir=corte_dir,
        tmp_dir=corte_dir / "tmp_rerender_c1_bruto_x",
        segmentos=[(0.0, 1.0), (2.0, 3.0)],
    )
    for caminho, conteudo in pipeline.files.items():
        caminho.write_text(conteudo, encoding="utf-8")
    return pipeline


def _rodar(corte_dir: Path, cmd: list[str]) -> int:
    # Como o worker roda: o `cmd` acha o `.bat` na pasta do corte. Há shells que ligam
    # esta variável, e com ela o `cmd` não procura na pasta atual.
    ambiente = {
        k: v for k, v in os.environ.items() if k.upper() != "NODEFAULTCURRENTDIRECTORYINEXEPATH"
    }
    return subprocess.run(
        cmd, cwd=corte_dir, env=ambiente, stdin=subprocess.DEVNULL, capture_output=True, timeout=60
    ).returncode


def test_o_bruto_montado_chega_com_o_nome_final(corte_dir):
    pipeline = _montar(corte_dir)

    assert _rodar(corte_dir, pipeline.cmd) == 0

    assert (corte_dir / "clip_raw_1.mkv").stat().st_size > 1024
    assert not (pipeline.tmp_dir / "bruto_montado.mkv").exists()


def test_concat_que_falha_avisa_e_nao_deixa_clip_raw(corte_dir):
    pipeline = _montar(corte_dir)
    (corte_dir / "concat_list.txt").write_text("file 'nao_existe.mkv'", encoding="utf-8")

    assert _rodar(corte_dir, pipeline.cmd) != 0

    assert not (corte_dir / "clip_raw_1.mkv").exists()


def test_o_concat_escreve_na_temporaria_e_nao_no_nome_final(corte_dir):
    pipeline = _montar(corte_dir)
    (concat,) = [
        linha
        for linha in pipeline.files[corte_dir / "job_bruto.bat"].splitlines()
        if "-f concat" in linha
    ]

    ffmpeg, _, entrega = concat.partition(" && ")

    assert "tmp_rerender_c1_bruto_x" in ffmpeg.rsplit("-y ", 1)[1]
    assert "clip_raw_1.mkv" not in ffmpeg
    assert entrega.startswith("move /y ")
