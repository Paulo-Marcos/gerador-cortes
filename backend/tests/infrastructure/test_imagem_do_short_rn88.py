"""O ajuste do short põe a boca no tempo da voz, com o ffmpeg de verdade (RN-88).

O bruto tem um clarão na webcam e outro na tela, no mesmo instante, e o bipe da voz 200 ms
antes deles. O que se mede é o arquivo que sai: em que instante cada um aparece.
"""

import shutil
import subprocess

import cv2
import numpy as np
import pytest
from app.domain.short.arranjo_short import de_chave, montar_modelo
from app.domain.short.formato_video import Resolucao
from app.domain.short.palco_short import montar_plano
from app.infrastructure.render.ffmpeg_short import (
    FUNDO_ECO,
    build_palco_vertical_cmd,
    build_recorte_vertical_cmd,
)
from app.infrastructure.render.imagem_adiantada import ImagemAdiantada
from app.services.sincronia_do_short import ImagemDoShort

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="exige ffmpeg no PATH"),
]

# A webcam em cima e a tela embaixo, na mesma coluna: o recorte 9:16 sem palco pega as duas.
WEBCAM = (220, 0, 200, 180)
REGIOES = {
    "pessoa": {"x": 220, "y": 0, "w": 200, "h": 180},
    "tela": {"x": 220, "y": 180, "w": 200, "h": 180},
}
VOZ = 2.0
CLARAO = 2.2  # a imagem chega 200 ms depois da voz


@pytest.fixture(scope="module", params=["30", "60", "30000/1001"])
def bruto(request, tmp_path_factory):
    arquivo = tmp_path_factory.mktemp("bruto") / "bruto.mkv"
    claroes = ",".join(
        f"drawbox=x=220:y={y}:w=200:h=180:color=white:t=fill"
        f":enable='between(t,{CLARAO - 0.001},{CLARAO + 0.3})'"
        for y in (0, 180)
    )
    _rodar(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c=0x202020:s=640x360:r={request.param}:d=5"]
        + ["-f", "lavfi", "-i", f"aevalsrc='0.5*sin(880*PI*t)*between(t,{VOZ},{VOZ + 0.3})':d=5"]
        + ["-vf", claroes, "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "pcm_s16le", arquivo]
    )
    return arquivo


def _rodar(cmd) -> bytes:
    return subprocess.run(
        [str(c) for c in cmd], check=True, capture_output=True, timeout=120
    ).stdout


def _medir(video, em_cima: str, embaixo: str) -> dict[str, float]:
    """Quando a voz e o clarão de cada metade do short começam, em segundos."""
    pcm = _rodar(
        ["ffmpeg", "-v", "error", "-i", video, "-ac", "1", "-ar", "8000"] + ["-f", "s16le", "-"]
    )
    voz = float(np.argmax(np.abs(np.frombuffer(pcm, np.int16)) > 4000)) / 8000
    captura = cv2.VideoCapture(str(video))
    fps, cima, baixo = captura.get(cv2.CAP_PROP_FPS), [], []
    while True:
        ok, quadro = captura.read()
        if not ok:
            break
        cima.append(quadro[500:800, 500:580].mean())
        baixo.append(quadro[1260:1620, 500:580].mean())
    quando = {
        n: float(np.argmax(np.array(v) > 140)) / fps for n, v in ((em_cima, cima), (embaixo, baixo))
    }
    return {"voz": voz, **quando, "duracao": len(cima) / fps}


def _recortar(bruto, saida, imagem, *, palco, fundo="0x303848"):
    janela = {"inicio_seg": 1.017, "duracao_seg": 3.0, "filtro": None}
    if palco:
        plano = montar_plano(montar_modelo(de_chave("dividida_empilhada"), REGIOES), REGIOES)
        construir = imagem.mover(build_palco_vertical_cmd)
        _rodar(construir(bruto, saida, plano=plano, fundo_cor=fundo, **janela))
    else:
        construir = imagem.mover(build_recorte_vertical_cmd)
        _rodar(construir(bruto, saida, origem=Resolucao(640, 360), **janela))
    # O palco dividido põe a tela em cima; o recorte cru repete o bruto, com a webcam em cima.
    return _medir(saida, *(("tela", "webcam") if palco else ("webcam", "tela")))


@pytest.mark.parametrize(("palco", "fundo"), [(True, "0x303848"), (True, FUNDO_ECO), (False, "")])
@pytest.mark.parametrize(
    ("alvo", "webcam_ms", "tela_ms"), [("webcam", 0, 200), ("imagem", 0, 0), (None, 200, 200)]
)
def test_so_o_alvo_anda_e_a_voz_fica(bruto, tmp_path, palco, fundo, alvo, webcam_ms, tela_ms):
    imagem = _mover(200, WEBCAM if alvo == "webcam" else None) if alvo else ImagemDoShort()

    saiu = _recortar(bruto, tmp_path / "s.mp4", imagem, palco=palco, fundo=fundo)

    assert saiu["voz"] == pytest.approx(VOZ - 1.017, abs=0.03), "a voz não anda"
    assert (saiu["webcam"] - saiu["voz"]) * 1000 == pytest.approx(webcam_ms, abs=40)
    assert (saiu["tela"] - saiu["voz"]) * 1000 == pytest.approx(tela_ms, abs=40)
    assert saiu["duracao"] == pytest.approx(3.0, abs=0.04), "a duração não muda"


def test_a_imagem_adiantada_tambem_se_corrige(bruto, tmp_path):
    imagem = _mover(-300, None)
    saiu = _recortar(bruto, tmp_path / "s.mp4", imagem, palco=True)
    assert (saiu["webcam"] - saiu["voz"]) * 1000 == pytest.approx(500, abs=40)


def _mover(atraso_ms, caixa, inicio=0.0, fim=5.0):
    return ImagemDoShort((ImagemAdiantada(inicio, fim, atraso_ms, caixa),))


# Sem pedaço nenhum, e com um que cai fora desta fatia do short.
@pytest.mark.parametrize("imagem", [ImagemDoShort(), _mover(500, WEBCAM, 4.5, 5.0)])
def test_sem_ajuste_o_comando_e_o_de_sempre(tmp_path, imagem):
    entrada, saida = tmp_path / "b.mkv", tmp_path / "s.mp4"
    opcoes = {"inicio_seg": 1.0, "duracao_seg": 3.0, "origem": Resolucao(640, 360)}
    mover = imagem.mover
    assert mover(build_recorte_vertical_cmd)(
        entrada, saida, **opcoes
    ) == build_recorte_vertical_cmd(entrada, saida, **opcoes)


def test_a_webcam_colada_nao_deixa_borda(tmp_path):
    """O quadro colado cai no mesmo lugar: numa cena parada, o short não muda."""
    cena, bruto = tmp_path / "cena.png", tmp_path / "parado.mkv"
    ruido = np.random.default_rng(3).integers(0, 255, (45, 80, 3), np.uint8)
    cv2.imwrite(str(cena), cv2.resize(ruido, (640, 360), interpolation=cv2.INTER_CUBIC))
    _rodar(
        ["ffmpeg", "-y", "-loop", "1", "-r", "30", "-t", "5", "-i", cena, "-f", "lavfi", "-i"]
        + ["anullsrc=d=5", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-qp", "0", "-shortest", bruto]
    )
    quadros = []
    for nome, imagem in (("sem", ImagemDoShort()), ("com", _mover(200, (221, 7, 199, 173)))):
        saida = tmp_path / f"{nome}.mp4"
        janela = {"inicio_seg": 1.0, "duracao_seg": 1.0, "filtro": None}
        construir = imagem.mover(build_recorte_vertical_cmd)
        _rodar(construir(bruto, saida, origem=Resolucao(640, 360), **janela))
        captura = cv2.VideoCapture(str(saida))
        captura.set(cv2.CAP_PROP_POS_FRAMES, 10)
        quadros.append(captura.read()[1].astype(int))
    assert np.abs(quadros[0] - quadros[1]).max() <= 12


def test_trecho_repetido_dentro_de_outro_nao_encurta_o_ajuste(bruto, tmp_path):
    """O gancho repete um pedaço do trecho longo: ele começa por último e acaba primeiro."""
    longo, gancho = _mover(200, None).pedacos, _mover(200, None, 1.1, 1.3).pedacos
    saiu = _recortar(bruto, tmp_path / "s.mp4", ImagemDoShort(longo + gancho), palco=False)
    assert (saiu["webcam"] - saiu["voz"]) * 1000 == pytest.approx(0, abs=40)
