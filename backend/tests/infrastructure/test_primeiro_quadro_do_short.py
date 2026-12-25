"""O short com palco já abre com o vídeo, e não com um quadro só de fundo.

O defeito dependia de onde o trecho começa em relação aos quadros do bruto; por isso o
que se mede são os quadros do arquivo que sai, com o ffmpeg de verdade.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import cv2
import pytest
from app.domain.short.arranjo_short import de_chave, montar_modelo
from app.domain.short.palco_short import montar_plano
from app.infrastructure.render.ffmpeg_short import FUNDO_ECO, build_palco_vertical_cmd

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="exige ffmpeg no PATH"),
]

REGIOES = {"pessoa": {"x": 40, "y": 140, "w": 1840, "h": 814}}
COR = "0x303848"


def _rodar(cmd: list) -> None:
    subprocess.run([str(c) for c in cmd], check=True, capture_output=True, timeout=120)


def _brilhos(arquivo: Path) -> list[float]:
    """O brilho no meio de cada quadro: branco é o vídeo, escuro é o fundo."""
    captura = cv2.VideoCapture(str(arquivo))
    brilhos = []
    while True:
        ok, quadro = captura.read()
        if not ok:
            return brilhos
        brilhos.append(float(quadro[900:1000, 500:580].mean()))


@pytest.mark.parametrize("arranjo", ["pessoa_em_janela", "cheia"])
@pytest.mark.parametrize("fundo", [COR, FUNDO_ECO])
@pytest.mark.parametrize(
    ("container", "fps", "inicio"),
    [
        ("mp4", "30", 1.0),
        ("mp4", "30", 1.01),
        # Sobra um quadro a 8 ms do zero: é onde o eco também abria sozinho.
        ("mp4", "30", 1.025),
        ("mp4", "30000/1001", 2.345),
        ("mkv", "30", 0.0),
    ],
)
def test_todo_quadro_tem_o_video(tmp_path, arranjo, fundo, container, fps, inicio):
    bruto = tmp_path / f"bruto.{container}"
    branco = f"color=c=white:s=1920x1080:r={fps}:d=4"
    _rodar(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", branco, "-f", "lavfi", "-i", "sine=d=4"]
        + ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", bruto]
    )
    saida = tmp_path / "short.mp4"
    plano = montar_plano(montar_modelo(de_chave(arranjo), REGIOES), REGIOES)

    _rodar(
        build_palco_vertical_cmd(
            bruto,
            saida,
            inicio_seg=inicio,
            duracao_seg=0.4,
            plano=plano,
            fundo_cor=fundo,
            filtro=None,
        )
    )

    brilhos = _brilhos(saida)
    assert len(brilhos) == 12, "a duração não muda"
    assert min(brilhos) > 200
