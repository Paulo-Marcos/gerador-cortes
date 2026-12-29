"""Quanto a imagem de um short anda em relação à voz, contra o bruto de onde ele saiu (RN-88).

Não olha a boca: num trecho de segundos ela não dá medida. Compara o movimento da webcam no
bruto com o do short, e a voz de um com a do outro. São a mesma cena e a mesma fala, então os
dois casam quase exatos e a conta custa segundos.
"""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path

import numpy as np
from app.infrastructure.render.ffmpeg_basic import FILTRO_AUDIO_SEM_LACUNAS

logger = logging.getLogger(__name__)

Caixa = tuple[int, int, int, int]

_FPS = 30
_LAG_MAX_QUADROS = 60
_VOZ_POR_SEG = 100
_TAXA_DA_VOZ = 16000
_TIMEOUT_S = 120
# Abaixo disto os dois não são a mesma cena: o short saiu de outro bruto, ou a legenda cobre.
_SEMELHANCA_MINIMA = 0.5
# O short inteiro em 90x160, olhado em pedaços: a webcam ocupa só uma parte dele.
_LARGURA, _ALTURA, _CELULA_X, _CELULA_Y = 90, 160, 15, 20


def medir_deslocamento(
    bruto: Path, short: Path, *, no_bruto: float, no_short: float, dura: float, webcam: Caixa
) -> int | None:
    """Quantos ms a imagem do short vem depois da do bruto, tirado o que a voz andou.

    ``None`` = não deu para comparar. Negativo = a imagem foi adiantada.
    """
    try:
        voz_ms, voz_casa = _andou(
            np.diff(_voz(bruto, no_bruto, dura)), np.diff(_voz(short, no_short, dura)), 150
        )
        origem = _movimento(_quadros(bruto, no_bruto, dura, (64, 64), webcam)).mean(axis=(1, 2))
        pronto = _movimento(_quadros(short, no_short, dura, (_LARGURA, _ALTURA)))
        celulas = [
            pronto[:, y : y + _CELULA_Y, x : x + _CELULA_X].mean(axis=(1, 2))
            for y in range(0, _ALTURA, _CELULA_Y)
            for x in range(0, _LARGURA, _CELULA_X)
        ]
        imagem, imagem_casa = max(
            (_andou(origem, celula, _LAG_MAX_QUADROS) for celula in celulas), key=lambda a: a[1]
        )
    except (subprocess.SubprocessError, OSError, ValueError) as exc:
        logger.warning("conferência da imagem: %s ilegível (%s)", short.name, exc)
        return None
    if min(voz_casa, imagem_casa) < _SEMELHANCA_MINIMA:
        return None
    return round(imagem * 1000 / _FPS - voz_ms * 1000 / _VOZ_POR_SEG)


def _andou(de: np.ndarray, para: np.ndarray, alcance: int) -> tuple[int, float]:
    """(quantos passos `para` vem depois de `de`, quanto os dois casam ali)."""
    n = min(len(de), len(para))
    if n <= alcance + _FPS:
        raise ValueError("trecho curto demais para comparar")
    melhor = (0, -1.0)
    for k in range(-alcance, alcance + 1):
        a = de[max(0, -k) : n - max(0, k)]
        b = para[max(0, k) : n + min(0, k)]
        casa = float(np.dot(_padronizar(a), _padronizar(b)) / len(a))
        if casa > melhor[1]:
            melhor = (k, casa)
    return melhor


def _padronizar(v: np.ndarray) -> np.ndarray:
    return (v - v.mean()) / (v.std() + 1e-9)


def _movimento(quadros: np.ndarray) -> np.ndarray:
    return np.abs(np.diff(quadros.astype(np.int16), axis=0))


def _quadros(
    video: Path, inicio: float, dura: float, tamanho: tuple[int, int], caixa: Caixa | None = None
) -> np.ndarray:
    largura, altura = tamanho
    recorte = f"crop={caixa[2]}:{caixa[3]}:{caixa[0]}:{caixa[1]}," if caixa else ""
    filtro = f"fps={_FPS}:start_time=0,{recorte}scale={largura}:{altura},format=gray"
    cru = np.frombuffer(
        _ffmpeg(video, inicio, dura, ["-an", "-vf", filtro, "-f", "rawvideo"]), np.uint8
    )
    n = len(cru) // (largura * altura)
    return cru[: n * largura * altura].reshape(n, altura, largura)


def _voz(video: Path, inicio: float, dura: float) -> np.ndarray:
    filtro = f"{FILTRO_AUDIO_SEM_LACUNAS},highpass=f=300,lowpass=f=3400"
    saida = ["-vn", "-af", filtro, "-ac", "1", "-ar", str(_TAXA_DA_VOZ), "-f", "s16le"]
    pcm = np.frombuffer(_ffmpeg(video, inicio, dura, saida), np.int16).astype(np.float32)
    passo = _TAXA_DA_VOZ // _VOZ_POR_SEG
    n = len(pcm) // passo
    return np.sqrt((pcm[: n * passo].reshape(n, passo) ** 2).mean(axis=1) + 1e-9)


def _ffmpeg(video: Path, inicio: float, dura: float, saida: list[str]) -> bytes:
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-ss", f"{inicio:.3f}", "-i", str(video)]
    cmd += ["-t", f"{dura:.3f}", *saida, "-"]
    return subprocess.run(cmd, capture_output=True, timeout=_TIMEOUT_S, check=True).stdout
