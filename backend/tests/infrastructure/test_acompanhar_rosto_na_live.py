"""Acompanhar o rosto (RN-62) com ffmpeg, OpenCV e o detector de verdade.

A live é sintética: moldura verde, câmera cinza e rostos DESENHADOS, que o cascade
reconhece. O que se mede são os pixels do arquivo que sai.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import cv2
import numpy as np
import pytest
from app.domain.short.arranjo_short import de_chave, montar_modelo
from app.domain.short.enquadramento_rosto import decidir_ponto_fixo
from app.domain.short.palco_short import montar_plano
from app.domain.short.rosto_no_recorte import LeituraDaCamera, posicionar
from app.infrastructure.render.ffmpeg_short import build_palco_vertical_cmd
from app.infrastructure.rosto_na_regiao import ler_regiao

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="exige ffmpeg no PATH"),
]

CAMERA = {"x": 40, "y": 140, "w": 1840, "h": 814}
VERDE = (64, 192, 32)  # BGR de 0x20c040, o da moldura da live
FUNDO = "0x303848"


def _desenhar_rosto(quadro: np.ndarray, x: int, y: int, raio: int) -> None:
    def r(valor: float) -> int:
        return int(valor * raio)

    cv2.ellipse(quadro, (x, y), (r(0.75), r(1)), 0, 0, 360, (150, 180, 215), -1)
    for lado in (-1, 1):
        olho = x + lado * r(0.32)
        cv2.ellipse(quadro, (olho, y - r(0.18)), (r(0.2), r(0.12)), 0, 0, 360, (60, 75, 95), -1)
        sobrancelha = ((olho - r(0.2), y - r(0.42)), (olho + r(0.2), y - r(0.34)))
        cv2.rectangle(quadro, *sobrancelha, (40, 50, 70), -1)
    nariz = ((x - r(0.08), y - r(0.2)), (x + r(0.08), y + r(0.2)))
    cv2.rectangle(quadro, *nariz, (175, 205, 235), -1)
    cv2.ellipse(quadro, (x, y + r(0.3)), (r(0.14), r(0.05)), 0, 0, 360, (90, 110, 140), -1)
    cv2.ellipse(quadro, (x, y + r(0.55)), (r(0.3), r(0.09)), 0, 0, 360, (70, 70, 130), -1)
    cv2.ellipse(quadro, (x, y - r(0.75)), (r(0.8), r(0.38)), 0, 180, 360, (30, 30, 40), -1)


def _live(pasta: Path, *rostos: tuple[int, int], camera: dict = CAMERA) -> Path:
    """Dois segundos de live com um rosto em cada `(x do quadro, raio)`."""
    quadro = np.full((1080, 1920, 3), VERDE, np.uint8)
    x, y, w, h = (camera[lado] for lado in "xywh")
    quadro[y : y + h, x : x + w] = (110, 105, 100)
    for centro, raio in rostos:
        _desenhar_rosto(quadro, centro, 560, raio)
    quadro[y : y + h, x : x + w] = cv2.GaussianBlur(quadro[y : y + h, x : x + w], (15, 15), 0)
    cv2.imwrite(str(pasta / "q.png"), quadro)
    caminho = pasta / "live.mp4"
    _rodar(
        ["ffmpeg", "-y", "-loop", "1", "-i", pasta / "q.png", "-t", "2", "-r", "10"]
        + ["-pix_fmt", "yuv420p", caminho]
    )
    return caminho


def _rodar(cmd: list) -> None:
    subprocess.run([str(c) for c in cmd], check=True, capture_output=True, timeout=120)


async def _short(live: Path, pasta: Path, recorte: dict, arranjo: str = "pessoa_em_janela"):
    """O caminho do serviço, sem o banco: `(quadro do short, plano, rosto)`."""
    regioes = {"pessoa": recorte}
    plano = montar_plano(montar_modelo(de_chave(arranjo), regioes), regioes)
    leitura = await ler_regiao(live, recorte, [0.3, 0.8, 1.3])
    veredito = decidir_ponto_fixo(leitura.quadros)
    plano, rosto = posicionar(
        plano, LeituraDaCamera(veredito.foco_x, veredito.motivo, leitura.livre)
    )
    saida = pasta / "short.mp4"
    _rodar(
        build_palco_vertical_cmd(
            live,
            saida,
            inicio_seg=0.0,
            duracao_seg=0.3,
            plano=plano,
            fundo_cor=FUNDO,
            filtro=None,
        )
    )
    _rodar(["ffmpeg", "-y", "-i", saida, "-frames:v", "1", pasta / "short.png"])
    return cv2.imread(str(pasta / "short.png")), plano, rosto


def _verdes(quadro: np.ndarray) -> int:
    azul, verde, vermelho = (quadro[..., canal].astype(int) for canal in range(3))
    return int(((verde > vermelho + 40) & (verde > azul + 40)).sum())


def _meio_do_rosto(quadro: np.ndarray) -> float:
    """O centro horizontal da pele desenhada, em fração da largura do short."""
    pele = (quadro[..., 2].astype(int) - quadro[..., 0]) > 45
    pele[:360] = pele[1420:] = False
    return float(np.nonzero(pele)[1].mean()) / quadro.shape[1]


@pytest.mark.asyncio
@pytest.mark.parametrize("x_do_rosto", [640, 1330])
async def test_o_rosto_fora_do_meio_sai_centrado(tmp_path, x_do_rosto):
    live = _live(tmp_path, (x_do_rosto, 220))

    quadro, _, rosto = await _short(live, tmp_path, CAMERA)

    assert rosto.estado.value == "no_rosto"
    assert _meio_do_rosto(quadro) == pytest.approx(0.5, abs=0.03)
    assert _verdes(quadro) == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("x_do_rosto", [260, 1660])
async def test_perto_da_borda_para_no_limite_sem_trazer_o_verde(tmp_path, x_do_rosto):
    live = _live(tmp_path, (x_do_rosto, 200))

    quadro, plano, rosto = await _short(live, tmp_path, CAMERA)

    recorte = plano.recortes[0]
    limite = 0 if x_do_rosto < 960 else recorte.escala[0] - recorte.slot.w
    assert rosto.estado.value == "no_limite"
    assert recorte.desloca[0] == pytest.approx(limite, abs=2)
    assert _verdes(quadro) == 0


@pytest.mark.asyncio
async def test_a_faixa_verde_dentro_do_recorte_tambem_nao_entra(tmp_path):
    """Centralizada, a janela não mostrava a faixa. Ir ao rosto não pode trazê-la."""
    # O recorte foi marcado com folga e leva 160 px da moldura à esquerda.
    live = _live(tmp_path, (430, 200), camera={"x": 200, "y": 140, "w": 1680, "h": 814})

    quadro, plano, rosto = await _short(live, tmp_path, CAMERA)

    sem_olhar_a_faixa, _ = posicionar(plano, LeituraDaCamera((430 - 40) / 1840, ""))
    assert sem_olhar_a_faixa.recortes[0].desloca[0] < 160 * 1080 / 814, "a prova exige risco real"
    assert rosto.estado.value == "no_limite"
    assert plano.recortes[0].desloca[0] < 681, "andou na direção do rosto"
    assert _verdes(quadro) == 0


@pytest.mark.asyncio
async def test_sem_rosto_o_arquivo_sai_como_sempre_saiu(tmp_path):
    live = _live(tmp_path)

    _, plano, rosto = await _short(live, tmp_path, CAMERA)

    regioes = {"pessoa": CAMERA}
    assert plano == montar_plano(montar_modelo(de_chave("pessoa_em_janela"), regioes), regioes)
    assert rosto.estado.value == "no_centro"


@pytest.mark.asyncio
async def test_com_dois_rostos_vai_no_maior(tmp_path):
    live = _live(tmp_path, (640, 220), (1550, 110))

    leitura = await ler_regiao(live, CAMERA, [0.5])
    _, plano, rosto = await _short(live, tmp_path, CAMERA)

    assert len(leitura.quadros[0]) == 2, "a prova só vale com os dois detectados"
    assert rosto.estado.value == "no_rosto"
    assert plano.recortes[0].desloca[0] < 681


@pytest.mark.asyncio
async def test_o_rosto_maior_fora_da_camera_nao_conta(tmp_path):
    """O vídeo assistido na tela compartilhada tem rosto, e pode ser o maior."""
    live = _live(tmp_path, (420, 130), (1300, 260))
    so_a_camera = {"x": 40, "y": 140, "w": 860, "h": 814}

    leitura = await ler_regiao(live, so_a_camera, [0.5])

    assert [len(q) for q in leitura.quadros] == [1]
    assert leitura.quadros[0][0].centro_x == pytest.approx((420 - 40) / 860, abs=0.03)


@pytest.mark.asyncio
@pytest.mark.parametrize("arranjo", ["pessoa_em_janela", "cheia"])
async def test_a_previa_desenhada_e_o_arquivo_mostram_o_mesmo_quadro(tmp_path, arranjo):
    live = _live(tmp_path, (640, 220))
    quadro, plano, _ = await _short(live, tmp_path, CAMERA, arranjo)

    # O que o canvas da prévia faz com `desenho`: recorta a origem, escala para o
    # destino e limita ao `recorta`.
    desenho = plano.recortes[0].desenho
    fonte = cv2.imread(str(tmp_path / "q.png"))
    o, d, r = desenho["origem"], desenho["destino"], desenho["recorta"]
    camera = cv2.resize(
        fonte[o["y"] : o["y"] + o["h"], o["x"] : o["x"] + o["w"]],
        (d["w"], d["h"]),
        interpolation=cv2.INTER_CUBIC,
    )
    x, y = r["x"] - d["x"], r["y"] - d["y"]
    previa = camera[y : y + r["h"], x : x + r["w"]]
    arquivo = quadro[r["y"] : r["y"] + r["h"], r["x"] : r["x"] + r["w"]]

    assert np.abs(previa.astype(int) - arquivo.astype(int)).mean() < 3
    deslocada = np.roll(previa, 12, axis=1)
    assert np.abs(deslocada.astype(int) - arquivo.astype(int)).mean() > 3, "a medida enxerga 12 px"
