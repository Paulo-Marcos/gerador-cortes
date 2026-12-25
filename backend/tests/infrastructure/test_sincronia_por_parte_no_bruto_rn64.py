"""RN-64: a parte ajustada à mão, quadro a quadro, num bruto de verdade.

Roda o ffmpeg sobre uma fonte sintética em que tudo é conhecido: cada quadro escreve o
próprio número na webcam e na tela, e a voz é um bipe por segundo, cada um com o seu
clarão. Num pedaço da fonte o clarão chega 700 ms depois do bipe, como a câmera e a tela
que atrasam juntas; no resto, junto com ele.

No Windows roda o `.bat` do bruto; fora dele, as mesmas linhas do ffmpeg, uma a uma.
"""

import shutil
import subprocess
import sys
from array import array
from pathlib import Path

import pytest
from app.domain.corte.sincronia_por_parte import PARTES_MAXIMAS
from app.infrastructure.render.bruto_pipeline import RemendoDaWebcam, build_bruto_pipeline
from app.infrastructure.render.imagem_adiantada import ImagemAdiantada

from tests.infrastructure import test_webcam_corrigida_no_bruto_d1330 as d1330
from tests.infrastructure.test_webcam_corrigida_no_bruto_d1330 import (
    ALTURA,
    FPS,
    LARGURA,
    _quadros,
    _rodar,
)

pytestmark = [
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg não está no PATH"),
    pytest.mark.integration,
]

BITS = 9
WEBCAM = (16, 32, 32 * BITS, 32)
FAIXA_DA_TELA_Y = 128
CLARAO = (0, 88, LARGURA, 24)  # entre as duas faixas de número
DURACAO = 14
TAXA = 16000
# O pedaço ruim da fonte: a imagem chega 700 ms (21 quadros) depois da voz.
RUIM = (5.0, 9.0)
ATRASO_MS = 700
TRECHO = (1.013, 12.0)


@pytest.fixture(scope="module")
def fonte(tmp_path_factory) -> Path:
    video = tmp_path_factory.mktemp("fonte_rn64") / "video.mkv"
    x, y, w, h = WEBCAM
    faixa = f"between(X,{x},{x + w - 1})"
    numeros = f"{faixa}*(between(Y,{y},{y + h - 1})+between(Y,{FAIXA_DA_TELA_Y},{FAIXA_DA_TELA_Y + h - 1}))"
    bit = f"mod(floor(N/pow(2,floor((X-{x})/32))),2)"
    no_clarao = f"between(Y,{CLARAO[1]},{CLARAO[1] + CLARAO[3] - 1})"
    atraso = f"if(between(T,{RUIM[0]},{RUIM[1]}),{ATRASO_MS / 1000},0)"
    aceso = f"lt(mod(T-{atraso}+1,1),0.099)"
    luma = f"if({numeros},40+160*{bit},if({no_clarao}*{aceso},235,80))"
    _rodar(
        ["ffmpeg", "-v", "error", "-y", "-nostdin", "-f", "lavfi", "-i"]
        + [f"color=c=black:s={LARGURA}x{ALTURA}:r={FPS},format=gray,geq=lum='{luma}'"]
        + ["-f", "lavfi", "-i"]
        # O tom sobe a cada segundo: um pedaço de voz repetido ou engolido muda o PCM.
        + [f"aevalsrc='if(lt(mod(t,1),0.1),0.8*sin(2*PI*(500+100*floor(t))*t),0)':s={TAXA}"]
        + ["-t", str(DURACAO), "-c:v", "libx264", "-preset", "ultrafast"]
        + ["-pix_fmt", "yuv420p", "-g", "15", "-c:a", "pcm_s16le", str(video)]
    )
    return video


def _gerar(fonte: Path, pasta: Path, trechos, remendo=None) -> Path:
    pasta.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        return d1330._gerar(fonte, pasta, trechos, remendo)
    pipeline = build_bruto_pipeline(
        video_path=fonte,
        out_path=pasta / "clip_raw.mkv",
        work_dir=pasta,
        tmp_dir=pasta,
        segmentos=trechos,
        remendo=remendo,
    )
    for caminho, conteudo in pipeline.files.items():
        caminho.write_text(conteudo, encoding="utf-8")
    script = next(c for p, c in pipeline.files.items() if p.suffix == ".bat")
    for linha in script.splitlines():
        if "ffmpeg " in linha:
            # O `bash` tem o `pushd` do `cmd`; o `sh` não.
            comando = ["bash", "-c", linha.split(" && move ")[0]]
            subprocess.run(comando, check=True, capture_output=True, timeout=120)
    return pasta / "bruto_montado.mkv"


def _remendo(*pedacos: ImagemAdiantada) -> RemendoDaWebcam:
    return RemendoDaWebcam(WEBCAM, (0,), (tuple(pedacos),))


def _numeros(video: Path) -> list[tuple[int, int]]:
    """(número na webcam, número na tela) de cada quadro."""

    def ler(quadro: bytes, y: int) -> int:
        linha = (y + 16) * LARGURA
        return sum((quadro[linha + WEBCAM[0] + 32 * b + 16] > 120) << b for b in range(BITS))

    return [(ler(q, WEBCAM[1]), ler(q, FAIXA_DA_TELA_Y)) for q in _quadros(video)]


def _pcm(video: Path) -> bytes:
    return _rodar(
        ["ffmpeg", "-v", "error", "-nostdin", "-i", str(video), "-vn", "-f", "s16le", "-"]
    )


def _bipes(video: Path) -> list[float]:
    amostras = array("h")
    amostras.frombytes(_pcm(video))
    bipes, ultimo = [], -TAXA
    for n, amostra in enumerate(amostras):
        if abs(amostra) > 8000:
            if n - ultimo > TAXA // 2:
                bipes.append(n / TAXA)
            ultimo = n
    return bipes


def _atrasos_por_bipe(video: Path) -> dict[int, float]:
    """Segundo da live -> quanto a imagem chega depois da voz, em segundos."""
    claroes = d1330._claroes(_quadros(video), (10, CLARAO[1] + 12), 160)
    medidos = {}
    for bipe in _bipes(video):
        depois = [c - bipe for c in claroes if -0.1 <= c - bipe < 0.9]
        if depois:
            medidos[round(bipe + TRECHO[0])] = depois[0]
    return medidos


# ─── sem ajuste: o que a parte tem de preservar ──────────────────────────────


@pytest.fixture(scope="module")
def sem_ajuste(fonte, tmp_path_factory) -> Path:
    return _gerar(fonte, tmp_path_factory.mktemp("sem_ajuste"), [TRECHO])


def test_a_fonte_tem_uma_parte_certa_e_outra_atrasada(sem_ajuste):
    # O controle: prova que a medida enxerga o defeito, e só onde ele está.
    atrasos = _atrasos_por_bipe(sem_ajuste)
    for segundo in (2, 3, 4, 10, 11):
        assert abs(atrasos[segundo]) <= 0.04, (segundo, atrasos)
    for segundo in (5, 6, 7, 8):
        assert abs(atrasos[segundo] - 0.7) <= 0.04, (segundo, atrasos)


# ─── a parte ajustada ────────────────────────────────────────────────────────


def test_a_parte_atrasada_entra_em_sincronia_e_a_certa_continua(fonte, tmp_path):
    bruto = _gerar(fonte, tmp_path, [TRECHO], _remendo(ImagemAdiantada(4.9, 8.3, ATRASO_MS, None)))
    atrasos = _atrasos_por_bipe(bruto)
    for segundo in (2, 3, 4, 5, 6, 7, 8, 10, 11):
        assert abs(atrasos[segundo]) <= 0.04, (segundo, atrasos)


def test_a_voz_e_o_numero_de_quadros_nao_mudam(fonte, sem_ajuste, tmp_path):
    bruto = _gerar(
        fonte,
        tmp_path,
        [TRECHO],
        _remendo(
            ImagemAdiantada(3.0, 4.5, 700, None),
            ImagemAdiantada(6.0, 7.25, -500, None),
        ),
    )
    assert _pcm(bruto) == _pcm(sem_ajuste)
    assert len(_quadros(bruto)) == len(_quadros(sem_ajuste))


def test_duas_partes_opostas_e_as_bordas_quadro_a_quadro(fonte, sem_ajuste, tmp_path):
    bruto = _gerar(
        fonte,
        tmp_path,
        [TRECHO],
        _remendo(
            ImagemAdiantada(3.0, 4.5, 700, None),
            ImagemAdiantada(6.0, 7.25, -500, None),
        ),
    )
    originais, ajustados = _numeros(sem_ajuste), _numeros(bruto)
    for (original, _), (webcam, tela) in zip(originais, ajustados, strict=True):
        # O próprio número diz o instante da live: a borda não pode vazar nem um quadro.
        instante = original / FPS
        esperado = 21 if 3.0 <= instante < 4.5 else -15 if 6.0 <= instante < 7.25 else 0
        assert (webcam - original, tela - original) == (esperado, esperado), instante


def test_partes_coladas_com_valores_diferentes(fonte, sem_ajuste, tmp_path):
    bruto = _gerar(
        fonte,
        tmp_path,
        [TRECHO],
        _remendo(ImagemAdiantada(3.0, 4.0, 733, None), ImagemAdiantada(4.0, 5.0, -733, None)),
    )
    for (original, _), (webcam, _tela) in zip(_numeros(sem_ajuste), _numeros(bruto), strict=True):
        instante = original / FPS
        esperado = 22 if 3.0 <= instante < 4.0 else -22 if 4.0 <= instante < 5.0 else 0
        assert webcam - original == esperado, instante


def test_so_a_camera_anda_quando_o_alvo_e_ela(fonte, sem_ajuste, tmp_path):
    # A automática (733 ms) em volta e a parte à mão (-200 ms) no meio: cada quadro tem um só.
    bruto = _gerar(
        fonte,
        tmp_path,
        [TRECHO],
        _remendo(
            ImagemAdiantada(TRECHO[0], 5.0, 733, WEBCAM),
            ImagemAdiantada(5.0, 7.0, -200, WEBCAM),
            ImagemAdiantada(7.0, TRECHO[1], 733, WEBCAM),
        ),
    )
    for (original, _), (webcam, tela) in zip(_numeros(sem_ajuste), _numeros(bruto), strict=True):
        esperado = -6 if 5.0 <= original / FPS < 7.0 else 22
        assert (webcam - original, tela - original) == (esperado, 0), original / FPS


def test_onde_falta_fonte_vale_o_quadro_original(fonte, tmp_path):
    comeco, fim = [(0.0, 2.0)], [(12.0, 14.0)]
    antes = _remendo(ImagemAdiantada(0.0, 2.0, -1000, None))
    depois = _remendo(ImagemAdiantada(12.0, 14.0, 1000, None))
    no_comeco = [w for w, _ in _numeros(_gerar(fonte, tmp_path / "comeco", comeco, antes))]
    no_fim = [w for w, _ in _numeros(_gerar(fonte, tmp_path / "fim", fim, depois))]
    assert len(no_comeco) == len(no_fim) == 60
    assert no_comeco == [*range(30), *range(30)]
    # O último quadro da fonte (419) já conta como fim: naquele instante vale o original.
    assert no_fim == [*range(390, 419), 389, *range(390, 420)]


def test_a_parte_desligada_sai_como_na_live(fonte, sem_ajuste, tmp_path):
    # Trecho tocado por uma parte, sem nada a colar: nem a automática entra.
    remendo = RemendoDaWebcam(WEBCAM, (733,), ((),))
    assert _numeros(_gerar(fonte, tmp_path, [TRECHO], remendo)) == _numeros(sem_ajuste)


# ─── a linha do .bat ─────────────────────────────────────────────────────────


def _linhas_do_bat(pasta: Path, video: Path, trechos, remendo) -> list[str]:
    pipeline = build_bruto_pipeline(
        video_path=video,
        out_path=pasta / "clip_raw.mkv",
        work_dir=pasta,
        tmp_dir=pasta,
        segmentos=trechos,
        remendo=remendo,
    )
    script = next(c for p, c in pipeline.files.items() if p.suffix == ".bat")
    return [linha for linha in script.splitlines() if "libx264" in linha]


def test_corte_sem_parte_gera_a_mesma_linha_de_antes(tmp_path):
    video, trechos = Path("video.mkv"), [(1.0, 5.0), (10.0, 20.0)]
    so_automatica = RemendoDaWebcam(WEBCAM, (733, 0))
    com_parte_longe = RemendoDaWebcam(WEBCAM, (733, 0), (None, None))
    assert _linhas_do_bat(tmp_path, video, trechos, so_automatica) == _linhas_do_bat(
        tmp_path, video, trechos, com_parte_longe
    )


@pytest.mark.parametrize("tamanho_da_pasta", [80, 220])
def test_o_maximo_de_partes_cabe_na_linha_do_cmd(tmp_path, tamanho_da_pasta):
    # O ffmpeg roda dentro do `.bat`, e o `cmd` corta a linha em 8191 caracteres.
    pasta = Path("C:/PRD") / ("x" * tamanho_da_pasta)
    video = pasta / "video_original.mkv"
    caixa = (1276, 1080, 1024, 1024)
    pedacos = []
    for n in range(PARTES_MAXIMAS):
        base = 36000.0 + n * 20
        pedacos.append(ImagemAdiantada(base, base + 10, 1000 + n, caixa))
        pedacos.append(ImagemAdiantada(base + 10, base + 20, 733, caixa))
    remendo = RemendoDaWebcam(caixa, (733,), (tuple(pedacos),))
    [linha] = _linhas_do_bat(tmp_path, video, [(36000.0, 36500.0)], remendo)
    assert len(linha) < 8191
