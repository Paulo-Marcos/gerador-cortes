"""A janela é decodificada uma vez para as duas camadas, sem mudar o que se mede.

A referência é o comando de antes, escrito aqui por extenso: um ffmpeg por camada para
os quadros e outro para a voz. O rosto é desenhado, com a boca abrindo no volume da voz.
"""

import hashlib
import shutil
import subprocess
import threading
import wave
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
import pytest
from app.domain.projeto.sincronia_da_live import LAG_MAX_QUADROS
from app.infrastructure import sincronia_da_boca
from app.infrastructure.sincronia_da_boca import _Trecho, decodificar_uma_vez, medir_janela
from app.services import sincronia_da_live as servico

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="sem ffmpeg")

WEBCAM = (10, 40, 260, 240)
TELA = (300, 20, 330, 320)
VAZIA = (0, 0, 60, 34)
ATRASO_DA_WEBCAM = 20  # quadros
INICIO = 3.0
_FPS, _DURACAO, _TAXA = 30, 25, 48000


def _desenhar_rosto(img, cx, cy, s, abertura):
    def elipse(x, y, rx, ry, cor, ini=0):
        eixos = (int(rx * s), int(ry * s))
        centro = (cx + int(x * s), cy + int(y * s))
        cv2.ellipse(img, centro, eixos, 0, ini, 360, cor, -1, cv2.LINE_AA)

    elipse(0, 0, 0.75, 1, 185)
    elipse(0, -0.75, 0.7, 0.35, 42, ini=180)
    for lado in (-0.3, 0.3):
        elipse(lado, -0.15, 0.2, 0.13, 118)
        elipse(lado, -0.32, 0.2, 0.05, 52)
        elipse(lado, -0.15, 0.13, 0.06, 230)
        elipse(lado, -0.15, 0.06, 0.06, 20)
    elipse(0, 0.22, 0.13, 0.06, 135)
    elipse(0, 0.55, 0.28, 0.04 + 0.14 * abertura, 65)


@pytest.fixture(scope="module")
def live(tmp_path_factory):
    pasta = tmp_path_factory.mktemp("live")
    rng = np.random.default_rng(5)
    n = _FPS * _DURACAO
    fala = np.repeat(rng.random(n // 4 + 1) ** 3, 4)[:n]
    amostras = np.repeat(fala, _TAXA // _FPS)
    with wave.open(str(pasta / "voz.wav"), "wb") as voz:
        voz.setnchannels(1)
        voz.setsampwidth(2)
        voz.setframerate(_TAXA)
        voz.writeframes((rng.normal(0, 5000, len(amostras)) * amostras).astype("<i2").tobytes())
    quadros = np.full((n, 360, 640), 90, dtype=np.uint8)
    for i, quadro in enumerate(quadros):
        balanco = int(6 * np.sin(i / 20))
        _desenhar_rosto(quadro, 140 + balanco, 160, 80, fala[max(0, i - ATRASO_DA_WEBCAM)])
        _desenhar_rosto(quadro, 465 - balanco, 180, 110, fala[i])
    video = pasta / "live.mkv"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", "640x360"]
        + ["-r", str(_FPS), "-i", "-", "-i", str(pasta / "voz.wav"), "-c:v", "libx264"]
        + ["-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", str(video)],
        input=quadros.tobytes(),
        check=True,
        timeout=120,
    )
    return video


def _decodificar_como_antes(video, saida):
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-ss", f"{INICIO:.3f}", "-i", str(video)]
    cmd += ["-t", "20.000", *saida, "-"]
    return subprocess.run(cmd, capture_output=True, timeout=120, check=True).stdout


def _quadros_como_antes(video, caixa):
    x, y, w, h = caixa
    lw, lh = w // 2 // 2 * 2, h // 2 // 2 * 2
    vf = f"fps=30,crop={w}:{h}:{x}:{y},scale={lw}:{lh},format=gray"
    bruto = _decodificar_como_antes(video, ["-an", "-vf", vf, "-f", "rawvideo"])
    return np.frombuffer(bruto, dtype=np.uint8).reshape(-1, lh, lw)


@pytest.fixture
def comandos(monkeypatch):
    """Os ffmpeg que a medição abre, com o que cada um devolveu."""
    feitos = []
    rodar = subprocess.run

    def espiar(cmd, **opcoes):
        resultado = rodar(cmd, **opcoes)
        feitos.append((cmd, opcoes, resultado.stdout))
        return resultado

    monkeypatch.setattr(sincronia_da_boca.subprocess, "run", espiar)
    return feitos


@pytest.mark.parametrize(
    "caixas",
    [[WEBCAM, TELA], [TELA, WEBCAM], [WEBCAM, WEBCAM], [WEBCAM]],
    ids=["webcam-tela", "tela-webcam", "caixas-iguais", "uma-so"],
)
def test_os_quadros_de_cada_camada_sao_os_mesmos_de_antes(live, caixas):
    trecho = _Trecho(live, INICIO, caixas)
    for caixa in caixas:
        antes = _quadros_como_antes(live, caixa)
        assert len(antes) == 600
        assert np.array_equal(trecho.quadros[caixa], antes)


def test_o_audio_e_o_mesmo_de_antes(live, comandos):
    assert len(_Trecho(live, INICIO, [WEBCAM, TELA]).voz) == 600
    [(_, _, lido)] = comandos
    filtro = ["-vn", "-af", "highpass=f=300,lowpass=f=3400", "-ac", "1", "-ar", "16000"]
    antes = _decodificar_como_antes(live, [*filtro, "-f", "s16le"])
    assert hashlib.md5(lido).hexdigest() == hashlib.md5(antes).hexdigest()


def test_o_atraso_medido_nao_muda_e_acha_a_webcam_atrasada(live):
    juntas = servico._medir_instante(live, INICIO, [WEBCAM, TELA])
    assert juntas == [medir_janela(live, INICIO, caixa) for caixa in (WEBCAM, TELA)]
    picos = [int(np.argmax(curva)) - LAG_MAX_QUADROS for curva in juntas]
    assert picos == [-ATRASO_DA_WEBCAM, 0]


def test_as_duas_camadas_decodificam_o_video_e_a_voz_uma_vez(live, comandos):
    servico._medir_instante(live, INICIO, [WEBCAM, TELA])
    assert ["-an" in cmd for cmd, _, _ in comandos] == [True, False]
    assert ["-vn" in cmd for cmd, _, _ in comandos] == [False, True]
    assert all(opcoes["timeout"] for _, opcoes, _ in comandos)


def test_sem_rosto_em_nenhuma_camada_nem_le_a_voz(live, comandos):
    assert servico._medir_instante(live, INICIO, [VAZIA]) == [None]
    assert ["-an" in cmd for cmd, _, _ in comandos] == [True]


def test_camada_sem_rosto_nao_tira_a_curva_da_outra(live):
    sem_rosto, tela = servico._medir_instante(live, INICIO, [VAZIA, TELA])
    assert sem_rosto is None
    assert tela == medir_janela(live, INICIO, TELA)


def test_fora_do_bloco_ou_noutra_janela_nada_e_reaproveitado(live, comandos):
    with decodificar_uma_vez(live, INICIO, [WEBCAM, TELA]):
        assert medir_janela(live, INICIO + 1, TELA) != medir_janela(live, INICIO, TELA)
    assert sincronia_da_boca._por_thread.trecho is None  # os quadros não ficam na memória
    medir_janela(live, INICIO, TELA)
    inicios = [cmd[cmd.index("-ss") + 1] for cmd, _, _ in comandos if "-an" in cmd]
    assert inicios == ["4.000", "3.000", "3.000"]


@pytest.mark.parametrize("leitura", ["quadros", "voz"])
def test_janelas_diferentes_decodificam_ao_mesmo_tempo(monkeypatch, leitura):
    # O `cached_property` do Python 3.11 tem uma trava por classe: com ele, as três
    # janelas em paralelo viravam fila, e a medição ficava mais lenta que antes.
    juntas = threading.Barrier(3, timeout=5)
    for funcao in ("_quadros_cinza", "_energia_da_voz"):
        monkeypatch.setattr(sincronia_da_boca, funcao, lambda *_a: juntas.wait())
    trechos = [_Trecho("v.mkv", inicio, [WEBCAM]) for inicio in (60.0, 120.0, 180.0)]
    with ThreadPoolExecutor(3) as threads:
        chegadas = list(threads.map(lambda trecho: getattr(trecho, leitura), trechos))
    assert sorted(chegadas) == [0, 1, 2]


@pytest.mark.asyncio
async def test_cada_janela_volta_para_a_camada_e_o_instante_certos(monkeypatch, tmp_path):
    def medir(_video, instante, caixa):
        return None if (instante, caixa) == (120.0, WEBCAM) else (instante, float(caixa[0]))

    monkeypatch.setattr(servico, "medir_janela", medir)
    janelas = await servico._medir_camadas(
        tmp_path / "v.mkv", [60.0, 120.0, 180.0], {"webcam": WEBCAM, "tela": TELA}
    )
    assert [j.curva for j in janelas["webcam"]] == [(60.0, 10.0), (180.0, 10.0)]
    assert [j.curva for j in janelas["tela"]] == [(60.0, 300.0), (120.0, 300.0), (180.0, 300.0)]
    assert [j.inicio_seg for j in janelas["tela"]] == [60.0, 120.0, 180.0]
