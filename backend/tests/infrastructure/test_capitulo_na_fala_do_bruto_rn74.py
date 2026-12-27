"""RN-74: a fala do capítulo toca no segundo escrito, medida no áudio de um bruto de verdade.

A live é sintética: silêncio, e um tom diferente onde cada assunto começa, em segundos
quebrados. O bruto sai do ffmpeg do app, e o começo de cada tom é medido no áudio dele.
"""

import shutil
import subprocess
from array import array

import pytest
from app.domain.corte.capitulos import capitulos_mostrados
from app.domain.corte.capitulos_por_ponto import ler_capitulos, prender_as_marcas
from app.domain.corte.pontos_da_fala import pontos_da_fala
from app.services.timeline_math import TimelineMath

from tests.infrastructure.test_sincronia_por_parte_no_bruto_rn64 import _gerar

pytestmark = [
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg não está no PATH"),
    pytest.mark.integration,
]

TAXA = 8000
# Onde cada assunto começa na live, e o tom dele. O corte vai de 3,2 s a 78 s.
ASSUNTOS = {"Um": (3.2, 400), "Dois": (21.87, 700), "Três": (41.43, 1000), "Quatro": (60.95, 1300)}
CORTE = (3.2, 78.0)
# A linha guarda o segundo inteiro, então o capítulo abre até 1 s antes da fala, nunca depois.
# A folga é a do áudio, que é cortado em blocos de amostras.
ADIANTA_ATE_SEG = 1.0
FOLGA_SEG = 0.05


@pytest.fixture(scope="module")
def live(tmp_path_factory):
    video = tmp_path_factory.mktemp("live_rn74") / "video.mkv"
    tons = "+".join(
        f"between(t,{inicio},{inicio + 1})*0.8*sin(2*PI*{hz}*t)" for inicio, hz in ASSUNTOS.values()
    )
    comando = ["ffmpeg", "-v", "error", "-y", "-nostdin", "-f", "lavfi"]
    comando += [
        "-i",
        "color=c=gray:s=64x64:r=30",
        "-f",
        "lavfi",
        "-i",
        f"aevalsrc='{tons}':s=48000",
    ]
    comando += ["-t", "80", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]
    subprocess.run([*comando, "-c:a", "pcm_s16le", str(video)], check=True, timeout=120)
    return video


def _transcricao() -> list[dict]:
    fala = []
    for titulo, (inicio, _hz) in ASSUNTOS.items():
        fala.append({"start": inicio, "end": inicio + 8, "texto": f"Assunto {titulo}."})
        fala.append({"start": inicio + 9, "end": inicio + 15, "texto": "E segue nele."})
    return fala


def _onde_toca(video, hz: int) -> float:
    """O segundo em que o tom de `hz` começa no áudio do arquivo."""
    saida = subprocess.run(
        ["ffmpeg", "-v", "error", "-nostdin", "-i", str(video), "-vn", "-ac", "1"]
        + ["-ar", str(TAXA), "-af", f"bandpass=f={hz}:width_type=h:w=60", "-f", "s16le", "-"],
        check=True,
        capture_output=True,
        timeout=120,
    ).stdout
    amostras = array("h", saida[: len(saida) // 2 * 2])
    pico = max(abs(a) for a in amostras)
    return next(i for i, a in enumerate(amostras) if abs(a) > pico / 2) / TAXA


def _conferir(video, linhas) -> None:
    """Quanto o capítulo abre antes da fala dele, medido no arquivo."""
    adianta = [_onde_toca(video, ASSUNTOS[c.titulo][1]) - c.inicio_seg for c in linhas]
    assert all(-FOLGA_SEG <= seg <= ADIANTA_ATE_SEG + FOLGA_SEG for seg in adianta), adianta


def test_a_fala_do_capitulo_toca_no_segundo_escrito_antes_e_depois_de_remover(live, tmp_path):
    inteiro = [CORTE]
    fala = TimelineMath.recalcular_transcricao(
        _transcricao(), [{"start": i, "end": f} for i, f in inteiro]
    )
    pontos = pontos_da_fala(fala)
    escolhidos = [
        {"ponto": p.numero, "titulo": titulo}
        for titulo in ASSUNTOS
        for p in pontos
        if p.texto == f"Assunto {titulo}."
    ]
    presos = prender_as_marcas(ler_capitulos(escolhidos, pontos, 74.8), inteiro)

    antes = capitulos_mostrados(presos, inteiro)
    assert [c.titulo for c in antes] == list(ASSUNTOS)
    _conferir(_gerar(live, tmp_path / "antes", inteiro), antes)

    # Três trechos removidos, em segundos quebrados, um deles colado no começo de um assunto.
    ficou = [(3.2, 9.05), (12.0, 34.07), (41.43, 53.61), (58.3, 78.0)]
    depois = capitulos_mostrados(presos, ficou)
    assert [(c.inicio_seg, c.titulo) for c in depois] == [
        (0, "Um"),
        (15, "Dois"),
        (27, "Três"),
        (42, "Quatro"),
    ]
    _conferir(_gerar(live, tmp_path / "depois", ficou), depois)
