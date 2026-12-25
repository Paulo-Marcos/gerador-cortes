"""O rosto e a faixa da live DENTRO de um recorte do bruto (RN-62).

O `detector_rosto` olha o quadro inteiro. Com palco isso erra de dois jeitos: o maior
rosto pode ser o de um vídeo na tela compartilhada, e uma câmera pequena, reduzida
junto com o quadro, fica abaixo do rosto mínimo. Aqui o quadro é recortado antes.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path

from app.domain.short.enquadramento_rosto import RostoDetectado
from app.infrastructure import detector_rosto

# O verde da moldura da live em HSV do OpenCV (H vai até 180): do limão ao
# verde-bandeira, saturado. Parede e planta costumam ficar abaixo dessa saturação.
_VERDE_MIN = (35, 110, 70)
_VERDE_MAX = (85, 255, 255)

# Quanto da altura da coluna precisa ser verde para ela contar como faixa.
_COLUNA_DE_FAIXA = 0.6

# Colunas a mais depois da faixa: a compressão borra a divisa.
_FOLGA_DA_DIVISA = 2


@dataclass(frozen=True)
class LeituraDaRegiao:
    """Os rostos de cada quadro e a parte sem faixa, em frações da largura da região."""

    quadros: list[list[RostoDetectado]]
    livre: tuple[float, float]


async def ler_regiao(video: Path, regiao: dict, instantes: list[float]) -> LeituraDaRegiao:
    """Lê os instantes pedidos numa thread: o cv2 é síncrono e prenderia o event loop.

    Levanta `DeteccaoIndisponivel` quando não dá para abrir o vídeo.
    """
    return await asyncio.to_thread(_ler_regiao, video, regiao, instantes)


def _ler_regiao(video: Path, regiao: dict, instantes: list[float]) -> LeituraDaRegiao:
    cv2 = detector_rosto._importar_cv2()
    cascata = detector_rosto._carregar_cascata()
    x, y, w, h = (int(regiao[lado]) for lado in ("x", "y", "w", "h"))

    captura = cv2.VideoCapture(str(video))
    if not captura.isOpened():
        raise detector_rosto.DeteccaoIndisponivel(f"OpenCV nao conseguiu abrir {video.name}")
    quadros: list[list[RostoDetectado]] = []
    esquerda, direita = 0.0, 1.0
    try:
        for segundo in instantes:
            quadro = detector_rosto.ler_quadro(cv2, captura, segundo)
            pedaco = None if quadro is None else quadro[y : y + h, x : x + w]
            if pedaco is None or pedaco.size == 0:
                quadros.append([])
                continue
            quadros.append(detector_rosto.rostos_no_quadro(cv2, cascata, pedaco))
            inicio, fim = _medir_parte_livre(cv2, pedaco)
            # O pior quadro manda: a janela é uma só para o trecho inteiro.
            esquerda, direita = max(esquerda, inicio), min(direita, fim)
    finally:
        captura.release()
    return LeituraDaRegiao(quadros, (esquerda, direita))


def _medir_parte_livre(cv2, pedaco) -> tuple[float, float]:
    """De onde até onde, em frações da largura, não há faixa verde nas laterais."""
    verde = cv2.inRange(cv2.cvtColor(pedaco, cv2.COLOR_BGR2HSV), _VERDE_MIN, _VERDE_MAX)
    e_faixa = ((verde > 0).mean(axis=0) >= _COLUNA_DE_FAIXA).tolist()
    largura = len(e_faixa)
    if all(e_faixa):
        # Tudo verde não é faixa, é o cenário (chroma): não há lateral a evitar.
        return 0.0, 1.0
    antes = e_faixa.index(False)
    depois = e_faixa[::-1].index(False)
    return (
        (antes + _FOLGA_DA_DIVISA) / largura if antes else 0.0,
        1 - (depois + _FOLGA_DA_DIVISA) / largura if depois else 1.0,
    )
