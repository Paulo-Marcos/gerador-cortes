"""D-1330: a webcam atrasada na live sai do bruto junto com a voz.

Roda o ffmpeg de verdade sobre uma fonte sintética: a cada 2 s, um bipe, um clarão na
"tela" junto dele e um clarão na "webcam" 700 ms depois, como a câmera do notebook
lento numa live real (+733 ms). No bruto corrigido, os três têm de coincidir.
"""

import os
import shutil
import subprocess
import sys
import tempfile
from array import array
from pathlib import Path

import pytest
from app.infrastructure.render.bruto_pipeline import RemendoDaWebcam, build_bruto_pipeline

pytestmark = [
    pytest.mark.skipif(sys.platform != "win32", reason="o bruto roda num .bat"),
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg não está no PATH"),
    pytest.mark.integration,
]

FPS = 30
QUADRO = 1 / FPS
TAXA = 16000
LARGURA, ALTURA = 320, 180
WEBCAM = (20, 40, 80, 60)
ATRASO_MS = 700
# Começam fora da grade de quadros. O bipe (segundo par da fonte) cai dentro de cada um;
# o clarão da webcam no segundo par + 0,7 s também, para a versão sem correção ser medível.
SEGMENTOS = [(1.013, 3.4), (5.227, 7.5), (9.611, 11.45)]
PRAZO = 120


def _rodar(cmd, cwd=None, env=None) -> bytes:
    """Saída em arquivo e árvore morta pelo PID no prazo: o ffmpeg do CI é um shim (D-1316)."""
    with tempfile.TemporaryFile() as saida, tempfile.TemporaryFile() as erros:
        proc = subprocess.Popen(
            cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=saida, stderr=erros
        )
        try:
            codigo = proc.wait(timeout=PRAZO)
        except subprocess.TimeoutExpired:
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, timeout=30
            )
            proc.wait(timeout=30)
            codigo = "prazo"
        erros.seek(0)
        assert codigo == 0, f"{codigo}: {erros.read()[-1500:].decode(errors='replace')}"
        saida.seek(0)
        return saida.read()


@pytest.fixture(scope="module")
def fonte(tmp_path_factory) -> Path:
    video = tmp_path_factory.mktemp("fonte_d1330") / "video.mkv"
    x, y, w, h = WEBCAM
    na_webcam = f"between(X,{x},{x + w - 1})*between(Y,{y},{y + h - 1})"
    claro_webcam = f"lt(mod(T-{ATRASO_MS / 1000}+2,2),0.1)"
    claro_tela = "lt(mod(T,2),0.1)"
    luma = f"if({na_webcam},if({claro_webcam},235,40),if({claro_tela},200,80))"
    _rodar(
        ["ffmpeg", "-v", "error", "-y", "-nostdin", "-f", "lavfi", "-i"]
        + [f"color=c=black:s={LARGURA}x{ALTURA}:r={FPS},format=gray,geq=lum='{luma}'"]
        + ["-f", "lavfi", "-i", f"aevalsrc='if(lt(mod(t,2),0.1),0.8*sin(2*PI*1000*t),0)':s={TAXA}"]
        + ["-t", "13", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-g", "15"]
        + ["-c:a", "pcm_s16le", str(video)]
    )
    return video


def _gerar(fonte: Path, pasta: Path, segmentos, remendo) -> Path:
    partes = pasta / "parts"
    partes.mkdir()
    pipeline = build_bruto_pipeline(
        video_path=fonte,
        out_path=pasta / "clip_raw.mkv",
        work_dir=pasta,
        tmp_dir=partes,
        segmentos=segmentos,
        remendo=remendo,
    )
    for caminho, conteudo in pipeline.files.items():
        caminho.write_text(conteudo, encoding="utf-8")
    ambiente = {
        k: v for k, v in os.environ.items() if k.upper() != "NODEFAULTCURRENTDIRECTORYINEXEPATH"
    }
    _rodar(pipeline.cmd, cwd=pasta, env=ambiente)
    return pasta / "clip_raw.mkv"


def _quadros(video: Path) -> list[bytes]:
    bruto = _rodar(
        ["ffmpeg", "-v", "error", "-nostdin", "-i", str(video), "-an"]
        + ["-f", "rawvideo", "-pix_fmt", "gray", "-"]
    )
    tamanho = LARGURA * ALTURA
    return [bruto[i : i + tamanho] for i in range(0, len(bruto) - tamanho + 1, tamanho)]


def _claroes(quadros: list[bytes], ponto: tuple[int, int], limiar: int) -> list[float]:
    """Instantes em que o ponto acende."""
    i = ponto[1] * LARGURA + ponto[0]
    acesos = [q[i] > limiar for q in quadros]
    return [n / FPS for n, aceso in enumerate(acesos) if aceso and (n == 0 or not acesos[n - 1])]


def _bipes(video: Path) -> list[float]:
    pcm = array("h")
    pcm.frombytes(
        _rodar(
            ["ffmpeg", "-v", "error", "-nostdin", "-i", str(video), "-vn", "-ac", "1"]
            + ["-ar", str(TAXA), "-af", "aresample=async=1:min_hard_comp=0.001"]
            + ["-f", "s16le", "-"]
        )
    )
    bipes, ultimo = [], -TAXA
    for n, amostra in enumerate(pcm):
        if abs(amostra) > 8000:
            if n - ultimo > TAXA // 2:
                bipes.append(n / TAXA)
            ultimo = n
    return bipes


NA_WEBCAM = (WEBCAM[0] + WEBCAM[2] // 2, WEBCAM[1] + WEBCAM[3] // 2)
NA_TELA = (250, 100)


def _maior_distancia(eventos: list[float], bipes: list[float]) -> float:
    assert len(eventos) == len(bipes) == len(SEGMENTOS), (eventos, bipes)
    return max(abs(e - b) for e, b in zip(eventos, bipes, strict=True))


def test_a_webcam_atrasada_sai_do_bruto_junto_com_a_voz(fonte, tmp_path):
    remendo = RemendoDaWebcam(WEBCAM, (ATRASO_MS,) * len(SEGMENTOS))
    bruto = _gerar(fonte, tmp_path, SEGMENTOS, remendo)
    quadros, bipes = _quadros(bruto), _bipes(bruto)
    assert _maior_distancia(_claroes(quadros, NA_WEBCAM, 140), bipes) <= QUADRO + 0.005
    assert _maior_distancia(_claroes(quadros, NA_TELA, 140), bipes) <= QUADRO + 0.005


def test_sem_remendo_a_webcam_sai_atrasada_como_na_live(fonte, tmp_path):
    # O controle: prova que o teste de cima enxerga o defeito.
    bruto = _gerar(fonte, tmp_path, SEGMENTOS, None)
    atraso = _maior_distancia(_claroes(_quadros(bruto), NA_WEBCAM, 140), _bipes(bruto))
    assert abs(atraso - ATRASO_MS / 1000) <= QUADRO + 0.005


def test_fora_da_webcam_o_quadro_e_a_duracao_nao_mudam(fonte, tmp_path):
    (tmp_path / "com").mkdir()
    (tmp_path / "sem").mkdir()
    remendo = RemendoDaWebcam(WEBCAM, (ATRASO_MS, 0, ATRASO_MS))
    com = _gerar(fonte, tmp_path / "com", SEGMENTOS, remendo)
    sem = _gerar(fonte, tmp_path / "sem", SEGMENTOS, None)
    quadros_com, quadros_sem = _quadros(com), _quadros(sem)
    assert len(quadros_com) == len(quadros_sem)
    assert _bipes(com) == _bipes(sem)
    x, y, w, h = WEBCAM
    borda = 16  # a compressão espalha a diferença até um macrobloco além do retângulo
    longe = [
        linha * LARGURA + coluna
        for linha in range(0, ALTURA, 7)
        for coluna in range(0, LARGURA, 7)
        if not (x - borda <= coluna < x + w + borda and y - borda <= linha < y + h + borda)
    ]
    for a, b in zip(quadros_com, quadros_sem, strict=True):
        assert max(abs(a[i] - b[i]) for i in longe) <= 6


def test_no_fim_da_live_vale_o_quadro_original(fonte, tmp_path):
    # Faltam 700 ms de fonte adiantada: o trecho sai inteiro, sem encolher nem travar.
    (tmp_path / "com").mkdir()
    (tmp_path / "sem").mkdir()
    fim = [(11.5, 13.0)]
    com = _quadros(_gerar(fonte, tmp_path / "com", fim, RemendoDaWebcam(WEBCAM, (ATRASO_MS,))))
    sem = _quadros(_gerar(fonte, tmp_path / "sem", fim, None))
    assert len(com) == len(sem) >= 44


def test_webcam_adiantada_no_comeco_da_live_nao_pede_fonte_antes_do_zero(tmp_path):
    pipeline = build_bruto_pipeline(
        video_path=Path("video.mkv"),
        out_path=tmp_path / "o.mkv",
        work_dir=tmp_path,
        tmp_dir=tmp_path,
        segmentos=[(0.2, 3.0), (10.0, 12.0)],
        remendo=RemendoDaWebcam(WEBCAM, (-500, -500)),
    )
    script = next(c for p, c in pipeline.files.items() if p.suffix == ".bat")
    primeira, segunda = [linha for linha in script.splitlines() if "libx264" in linha]
    assert "overlay" not in primeira
    assert "overlay" in segunda and "-ss 00:00:09.400" in segunda
