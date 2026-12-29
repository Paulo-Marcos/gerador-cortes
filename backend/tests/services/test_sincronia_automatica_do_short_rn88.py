"""O short sai no tempo sozinho, do banco ao arquivo, com o ffmpeg de verdade (RN-88).

O bruto é sintético: a voz e a webcam seguem a mesma curva, e a webcam vem depois. O que se
mede é o arquivo que sai.
"""

import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
import pytest_asyncio
from app.domain.projeto.sincronia_da_live import converter_caixa_em_pixels
from app.infrastructure import trechos_do_bruto
from app.infrastructure.conferencia_da_imagem import medir_deslocamento
from app.infrastructure.trechos_do_bruto import SincroniaAplicada
from app.models import Corte, Projeto, Short
from app.services import conferencia_da_sincronia, palco_shorts, sincronia_do_short
from app.services.render import render_short
from app.services.sincronia_da_live import VERSAO
from app.services.sincronia_do_bruto import obter_recortes_das_camadas

from tests.services.test_layout_segue_o_trecho import bancada  # noqa: F401 — fixture
from tests.services.test_short_segue_o_trecho import fabrica as fabrica_do_short  # noqa: F401

pytestmark = [
    pytest.mark.integration,
    pytest.mark.asyncio,
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="exige ffmpeg no PATH"),
]

FPS, LARGURA, ALTURA, DURA = 30, 640, 360, 30
ATRASO = 733


def _curva(t):
    """O quanto se fala em cada instante: um valor novo a cada 0,2 s."""
    valores = np.random.default_rng(7).random(400)
    return np.interp(np.asarray(t) + 5, np.arange(400) * 0.2, valores)


def _gravar_bruto(arquivo: Path, caixa, atraso) -> None:
    """`atraso(t)`: quantos segundos a webcam vem depois da voz em cada instante."""
    x, y, w, h = caixa
    t = np.arange(DURA * FPS) / FPS
    quadros = np.full((len(t), ALTURA, LARGURA), 50, np.uint8)
    quadros[:, y : y + h, x : x + w] = (40 + 180 * _curva(t - atraso(t)))[:, None, None]
    s = np.arange(DURA * 16000) / 16000
    voz = (_curva(s) * np.random.default_rng(1).normal(0, 6000, len(s))).astype(np.int16)
    pcm = arquivo.with_suffix(".pcm")
    pcm.write_bytes(voz.tobytes())
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "gray"]
    cmd += ["-s", f"{LARGURA}x{ALTURA}", "-r", str(FPS), "-i", "-"]
    cmd += ["-f", "s16le", "-ar", "16000", "-ac", "1", "-i", str(pcm), "-pix_fmt", "yuv420p"]
    cmd += ["-c:v", "libx264", "-preset", "ultrafast", "-c:a", "pcm_s16le", str(arquivo)]
    subprocess.run(cmd, input=quadros.tobytes(), check=True, timeout=120)


def _boca_depois_da_voz(video: Path, de: float, ate: float) -> float:
    """Em ms, no arquivo pronto: a webcam é o que mais muda no short."""
    ler = ["ffmpeg", "-v", "error", "-i", str(video)]
    cru = subprocess.run(
        [*ler, "-vf", "fps=30,scale=36:64,format=gray", "-f", "rawvideo", "-"],
        capture_output=True,
        check=True,
        timeout=60,
    ).stdout
    quadros = np.frombuffer(cru, np.uint8).reshape(-1, 64 * 36).astype(float)
    webcam = quadros[:, quadros.std(axis=0) > quadros.std(axis=0).max() * 0.8].mean(axis=1)
    pcm = np.frombuffer(
        subprocess.run(
            [*ler, "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
            capture_output=True,
            check=True,
            timeout=60,
        ).stdout,
        np.int16,
    ).astype(float)
    voz = np.sqrt((pcm[: len(pcm) // 160 * 160].reshape(-1, 160) ** 2).mean(axis=1))
    t = np.arange(de, ate, 0.01)
    da_voz = np.interp(t, np.arange(len(voz)) * 0.01, np.convolve(voz, np.ones(5) / 5, "same"))
    return max(
        range(-1000, 1001, 10),
        key=lambda ms: np.corrcoef(
            da_voz, np.interp(t + ms / 1000, np.arange(len(webcam)) / 30, webcam)
        )[0, 1],
    )


class Estudio:
    """O short de 5 s a 25 s de um bruto de 30 s, sobre a live de 1000 s a 1030 s."""

    def __init__(self, fabrica, tmp_path):
        self.b, self.fabrica, self.pasta = fabrica.b, fabrica, tmp_path
        self.bruto = fabrica.b.projetos / "p1" / "bruto.mkv"

    async def montar(self, *, atraso, degraus=(), inteira=0, webcam=(), versao=VERSAO, **medida):
        async with self.b.sessoes() as db, db.begin():
            corte = await db.get_one(Corte, "c1")
            projeto = await db.get_one(Projeto, "p1")
            corte.arquivo_clip_path = "/storage/projetos/p1/bruto.mkv"
            recorte = obter_recortes_das_camadas(corte, projeto)["webcam"]
            self.caixa = converter_caixa_em_pixels(recorte, LARGURA, ALTURA)
            camada = {
                "conclusiva": True,
                "degraus": [
                    {"inicio_seg": i, "fim_seg": f, "atraso_ms": ms, "conferido": True}
                    for i, f, ms in degraus
                ],
                "atraso_da_live_ms": inteira,
                **medida,
            }
            projeto.sincronia_da_live = json.dumps(
                {"versao": versao, "camadas": {"webcam": camada}}
            )
        self.bruto.parent.mkdir(parents=True, exist_ok=True)
        _gravar_bruto(self.bruto, self.caixa, atraso)
        trechos_do_bruto.gravar(
            self.bruto, [(1000.0, 1030.0)], 0, SincroniaAplicada([], [list(w) for w in webcam])
        )
        await self.fabrica.marcar((5, 25), foco_x=0.1)

    async def renderizar(self) -> Path:
        contexto = await render_short._montar_contexto("s1")
        saida = self.b.projetos / "p1" / "short.mp4"
        comando = render_short._comando_do_quadro(
            contexto, saida, inicio_seg=5.0, duracao_seg=20.0, com_filtro=False
        )
        subprocess.run([str(c) for c in comando], check=True, capture_output=True, timeout=120)
        await render_short._gravar_caminho(
            "s1",
            render_short.ResultadoRender(
                arquivo=saida,
                caminho_relativo="/storage/projetos/p1/short.mp4",
                fonte_legenda="",
                palavras=0,
                sincronia=contexto.imagem.registro,
            ),
            final=True,
        )
        return saida


@pytest_asyncio.fixture
async def estudio(fabrica_do_short, monkeypatch, tmp_path):  # noqa: F811
    for modulo in (sincronia_do_short, render_short, palco_shorts, conferencia_da_sincronia):
        monkeypatch.setattr(modulo, "AsyncSessionLocal", fabrica_do_short.b.sessoes)
    return Estudio(fabrica_do_short, tmp_path)


async def test_live_atrasada_e_bruto_sem_correcao_o_short_sai_no_tempo(estudio):
    await estudio.montar(atraso=lambda t: ATRASO / 1000, inteira=ATRASO)
    assert _boca_depois_da_voz(estudio.bruto, 3, 27) == pytest.approx(ATRASO, abs=40)

    short = await estudio.renderizar()

    assert _boca_depois_da_voz(short, 1, 18) == pytest.approx(0, abs=50)
    await conferencia_da_sincronia.conferir("s1")
    ajuste = await sincronia_do_short.obter_ajuste("s1")
    assert ajuste["modo"] == "automatico"
    assert ajuste["automatico"] == {"situacao": "corrige", "atraso_ms": ATRASO}
    assert ajuste["video"]["atraso_ms"] == ATRASO
    assert ajuste["video"]["conferencia"]["situacao"] == "aplicado"
    assert not ajuste["video_desatualizado"]


async def test_bruto_ja_corrigido_o_short_nao_mexe(estudio):
    await estudio.montar(
        atraso=lambda t: 0, degraus=[(900.0, 1100.0, ATRASO)], webcam=[(1000.0, 1030.0)]
    )
    short = await estudio.renderizar()
    assert _boca_depois_da_voz(short, 1, 18) == pytest.approx(0, abs=50)
    assert (await sincronia_do_short.obter_ajuste("s1"))["video"]["situacao"] == "ja_no_bruto"


async def test_atraso_so_num_pedaco_corrige_so_ele(estudio):
    # Do segundo 15 do bruto em diante, 500 ms: o bruto antigo não corrigiu.
    await estudio.montar(
        atraso=lambda t: np.where(t >= 15, 0.5, 0.0), degraus=[(1015.0, 1100.0, 500)]
    )
    short = await estudio.renderizar()
    assert _boca_depois_da_voz(short, 1, 9) == pytest.approx(0, abs=50)
    assert _boca_depois_da_voz(short, 11, 18) == pytest.approx(0, abs=50)


async def test_o_manual_vence_o_automatico(estudio):
    await estudio.montar(atraso=lambda t: ATRASO / 1000, inteira=ATRASO)
    await sincronia_do_short.ajustar("s1", 500, "webcam")
    short = await estudio.renderizar()
    assert _boca_depois_da_voz(short, 1, 18) == pytest.approx(ATRASO - 500, abs=50)

    await sincronia_do_short.ajustar("s1", 0, "webcam")
    short = await estudio.renderizar()
    assert _boca_depois_da_voz(short, 1, 18) == pytest.approx(ATRASO, abs=50)

    de_volta = await sincronia_do_short.ajustar("s1", None, "webcam")
    assert (de_volta["modo"], de_volta["video_desatualizado"]) == ("automatico", True)


async def test_a_conferencia_acusa_o_video_que_nao_andou(estudio):
    await estudio.montar(atraso=lambda t: ATRASO / 1000, inteira=ATRASO)
    short = await estudio.renderizar()
    async with estudio.b.sessoes() as db:
        como_saiu = (await db.get_one(Short, "s1")).sincronia_do_video
    await sincronia_do_short.ajustar("s1", 0, "webcam")
    await estudio.renderizar()
    async with estudio.b.sessoes() as db, db.begin():
        (await db.get_one(Short, "s1")).sincronia_do_video = como_saiu

    await conferencia_da_sincronia.conferir("s1")

    conferencia = (await sincronia_do_short.obter_ajuste("s1"))["video"]["conferencia"]
    assert conferencia["situacao"] == "fora"
    assert conferencia["sobra_ms"] == pytest.approx(ATRASO, abs=40)
    assert short.is_file()


async def test_a_conferencia_nao_inventa_quando_nao_ha_o_que_comparar(estudio, tmp_path):
    await estudio.montar(atraso=lambda t: 0)
    parado = tmp_path / "parado.mp4"
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=gray:s=360x640:r=30:d=20"]
    cmd += ["-f", "lavfi", "-i", "anullsrc", "-shortest", str(parado)]
    subprocess.run(cmd, check=True, timeout=60)
    pedido = {"no_bruto": 5.0, "no_short": 0.0, "dura": 12.0, "webcam": estudio.caixa}
    assert medir_deslocamento(estudio.bruto, parado, **pedido) is None
    assert medir_deslocamento(estudio.bruto, tmp_path / "sumiu.mp4", **pedido) is None
