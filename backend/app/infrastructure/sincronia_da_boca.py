"""Boca x voz numa janela de 20 s de um retângulo do vídeo (D-1323).

Infraestrutura de leitura: decodifica o trecho com o ffmpeg, acha o rosto com o
Haar do `detector_rosto` e devolve a **curva** de correlação entre o movimento da
boca e a variação da voz, para cada atraso de -45 a +45 quadros (ou do alcance
pedido em `lag_max`). Quem empilha e decide é o domínio
(`domain/projeto/sincronia_da_live`).

O método é o da D-602 (`docs/interno/lip-sync/`), com uma mudança medida na
D-1309: o rosto é procurado **só dentro do retângulo da camada** (a webcam ou a
tela do layout). Sem isso, numa live de react, o Haar mistura os dois rostos e
nenhum dos dois aparece.

Convenção da curva: o índice `k` vale o atraso `k - lag_max` quadros. Pico em atraso
positivo = a voz vem DEPOIS da boca.
"""

from __future__ import annotations

import logging
import subprocess
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import numpy as np
from app.domain.projeto.sincronia_da_live import DURACAO_DA_JANELA_SEG, FPS, LAG_MAX_QUADROS
from app.infrastructure.detector_rosto import criar_cascata_de_rosto
from app.infrastructure.render.ffmpeg_basic import FILTRO_AUDIO_SEM_LACUNAS

logger = logging.getLogger(__name__)

Caixa = tuple[int, int, int, int]  # (x, y, largura, altura) no quadro do vídeo, em pixels

_TAXA_DA_VOZ = 16000
_TIMEOUT_S = 180
# Abaixo do normal: a medição roda ao lado do render, e usa só o processador que ele deixa
# livre (com a mesma prioridade, um render de 31 s levou 53 s). A constante só existe no
# Windows, onde o app roda.
_SEM_DISPUTAR_COM_O_RENDER = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
# Abaixo de 8 acertos em 20 quadros amostrados, o "rosto" é sorte do Haar.
_ROSTOS_MINIMOS = 8
_AMOSTRAS_DE_ROSTO = 20
_ROSTO_MINIMO_PX = 40
# A boca é o terço de baixo da caixa do rosto (de 60% a 100% da altura).
_BOCA_DESDE = 0.60

_por_thread = threading.local()


def _cascata():
    """Um classificador por thread: a medição roda janelas em paralelo."""
    if not hasattr(_por_thread, "cascata"):
        _por_thread.cascata = criar_cascata_de_rosto()
    return _por_thread.cascata


class _Trecho:
    """Os 20 s de uma janela, decodificados uma vez para todas as camadas.

    Lê sob demanda e guarda: o vídeo sai com todas as `caixas_px` na mesma passada, e a
    voz, que é a mesma para todas, só é lida se alguma camada tiver rosto.

    São dois ffmpeg, e não um: com vídeo e áudio na mesma entrada, a leitura do áudio às
    vezes começa um pacote antes, e o AAC e o Opus decodificam amostras diferentes.
    """

    def __init__(self, video: Path, inicio_seg: float, caixas_px: list[Caixa]) -> None:
        self._video = video
        self._inicio_seg = inicio_seg
        self._caixas_px = caixas_px
        self._quadros: dict[Caixa, np.ndarray] | None = None
        self._voz: np.ndarray | None = None

    def cobre(self, video: Path, inicio_seg: float, caixa_px: Caixa) -> bool:
        mesma_janela = (video, inicio_seg) == (self._video, self._inicio_seg)
        return mesma_janela and caixa_px in self._caixas_px

    # Sem `cached_property`: no Python 3.11 a trava dele é da classe, e as janelas em
    # paralelo decodificariam em fila.
    @property
    def quadros(self) -> dict[Caixa, np.ndarray]:
        if self._quadros is None:
            self._quadros = _quadros_cinza(self._video, self._inicio_seg, self._caixas_px)
        return self._quadros

    @property
    def voz(self) -> np.ndarray:
        if self._voz is None:
            self._voz = _energia_da_voz(self._video, self._inicio_seg)
        return self._voz


@contextmanager
def decodificar_uma_vez(video: Path, inicio_seg: float, caixas_px: list[Caixa]) -> Iterator[None]:
    """Dentro do bloco, `medir_janela` lê todas as `caixas_px` desta janela numa passada só.

    Vale para a thread que abriu o bloco; ao sair, os quadros são soltos da memória.
    """
    _por_thread.trecho = _Trecho(video, inicio_seg, caixas_px)
    try:
        yield
    finally:
        _por_thread.trecho = None


def _obter_trecho(video: Path, inicio_seg: float, caixa_px: Caixa) -> _Trecho:
    aberto: _Trecho | None = getattr(_por_thread, "trecho", None)
    if aberto and aberto.cobre(video, inicio_seg, caixa_px):
        return aberto
    return _Trecho(video, inicio_seg, [caixa_px])


def medir_janela(
    video: Path, inicio_seg: float, caixa_px: Caixa, lag_max: int = LAG_MAX_QUADROS
) -> tuple[float, ...] | None:
    """A curva da janela, ou `None` quando não há rosto ou a decodificação falha.

    Várias caixas da mesma janela: chame dentro de `decodificar_uma_vez`.
    """
    trecho = _obter_trecho(video, inicio_seg, caixa_px)
    try:
        boca = _recorte_da_boca(trecho.quadros[caixa_px])
        if boca is None:
            return None
        voz = trecho.voz
    except (subprocess.SubprocessError, OSError, ValueError) as exc:
        logger.warning("sincronia: janela %.0fs ilegível (%s)", inicio_seg, exc)
        return None
    movimento = np.abs(np.diff(boca, axis=0)).mean(axis=(1, 2))
    return calcular_curva_de_correlacao(movimento, np.abs(np.diff(voz))[: len(movimento)], lag_max)


def calcular_curva_de_correlacao(
    movimento: np.ndarray, voz: np.ndarray, lag_max: int = LAG_MAX_QUADROS
) -> tuple[float, ...]:
    """Correlação normalizada de `movimento[n]` com `voz[n + k]`, k de -lag_max a +lag_max."""
    n = min(len(movimento), len(voz))
    mov, vz = _z(movimento[:n]), _z(voz[:n])
    curva = []
    for k in range(-lag_max, lag_max + 1):
        a = vz[k:] if k >= 0 else vz[:k]
        v = mov[: len(a)] if k >= 0 else mov[-len(a) :]
        curva.append(float(np.dot(_z(v), _z(a)) / len(a)) if len(a) else 0.0)
    return tuple(curva)


def _z(v: np.ndarray) -> np.ndarray:
    return (v - v.mean()) / (v.std() + 1e-9)


def _quadros_cinza(
    video: Path, inicio_seg: float, caixas_px: list[Caixa]
) -> dict[Caixa, np.ndarray]:
    """Os quadros de cada caixa, em cinza, com o vídeo decodificado uma vez só."""
    caixas = list(dict.fromkeys(caixas_px))
    tamanhos = [_metade(caixa) for caixa in caixas]
    largura = max(lw for lw, _ in tamanhos)
    altura = sum(lh for _, lh in tamanhos)
    bruto = _ffmpeg(
        video, inicio_seg, ["-an", "-vf", _montar_filtro(caixas, largura), "-f", "rawvideo"]
    )
    n = len(bruto) // (largura * altura)
    pilha = np.frombuffer(bruto, dtype=np.uint8, count=n * largura * altura)
    pilha = pilha.reshape(n, altura, largura)
    quadros, topo = {}, 0
    for caixa, (lw, lh) in zip(caixas, tamanhos, strict=True):
        quadros[caixa] = pilha[:, topo : topo + lh, :lw]
        topo += lh
    return quadros


def _metade(caixa_px: Caixa) -> tuple[int, int]:
    # metade da resolução nativa: a boca ainda fica com ~100 px (a D-602 mostrou
    # que a resolução não era o gargalo) e o Haar roda 4x mais rápido
    _, _, w, h = caixa_px
    return max(2, w // 2 // 2 * 2), max(2, h // 2 // 2 * 2)


def _montar_filtro(caixas: list[Caixa], largura: int) -> str:
    """Recorta cada caixa e as empilha num quadro só, que sai por um pipe só."""
    recortes = []
    for x, y, w, h in caixas:
        lw, lh = _metade((x, y, w, h))
        recortes.append(f"crop={w}:{h}:{x}:{y},scale={lw}:{lh},format=gray,pad={largura}:{lh}")
    if len(recortes) == 1:  # o vstack não aceita uma entrada só
        return f"fps={FPS},{recortes[0]}"
    n = len(recortes)
    entradas = "".join(f"[e{i}]" for i in range(n))
    ramos = ";".join(f"[e{i}]{recorte}[r{i}]" for i, recorte in enumerate(recortes))
    saidas = "".join(f"[r{i}]" for i in range(n))
    return f"fps={FPS},split={n}{entradas};{ramos};{saidas}vstack=inputs={n}"


def _recorte_da_boca(quadros: np.ndarray) -> np.ndarray | None:
    if len(quadros) < FPS:
        return None
    achados = []
    for i in np.linspace(0, len(quadros) - 1, _AMOSTRAS_DE_ROSTO, dtype=int):
        rostos = _cascata().detectMultiScale(
            quadros[i], 1.1, 5, minSize=(_ROSTO_MINIMO_PX, _ROSTO_MINIMO_PX)
        )
        # Um rosto por quadro, o maior: com dois, a mediana cairia entre eles.
        if len(rostos):
            achados.append(max(rostos, key=lambda r: r[2] * r[3]))
    if len(achados) < _ROSTOS_MINIMOS:
        return None
    x, y, w, h = np.median(np.array(achados), axis=0).astype(int)
    return quadros[:, y + int(h * _BOCA_DESDE) : y + h, x : x + w].astype(np.float32)


def _energia_da_voz(video: Path, inicio_seg: float) -> np.ndarray:
    """RMS da banda de voz (300-3400 Hz) por quadro, no instante em que toca.

    O bruto tem um buraco de som em cada emenda (D-1312); a live é contínua.
    """
    filtro = f"{FILTRO_AUDIO_SEM_LACUNAS},highpass=f=300,lowpass=f=3400"
    bruto = _ffmpeg(
        video,
        inicio_seg,
        ["-vn", "-af", filtro, "-ac", "1", "-ar", str(_TAXA_DA_VOZ)] + ["-f", "s16le"],
    )
    pcm = np.frombuffer(bruto, dtype=np.int16).astype(np.float32)
    passo = _TAXA_DA_VOZ // FPS
    n = len(pcm) // passo
    if n == 0:
        raise ValueError("trecho sem áudio")
    return np.sqrt((pcm[: n * passo].reshape(n, passo) ** 2).mean(axis=1) + 1e-9)


def _ffmpeg(video: Path, inicio_seg: float, saida: list[str]) -> bytes:
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-ss", f"{inicio_seg:.3f}", "-i", str(video)]
    cmd += ["-t", f"{DURACAO_DA_JANELA_SEG:.3f}", *saida, "-"]
    return subprocess.run(
        cmd,
        capture_output=True,
        timeout=_TIMEOUT_S,
        check=True,
        creationflags=_SEM_DISPUTAR_COM_O_RENDER,
    ).stdout
