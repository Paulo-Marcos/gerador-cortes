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

# A divisa da faixa é uma reta de cima a baixo: a cor muda ao menos isto, de uma coluna
# para outra alguns pixels adiante, na maior parte das linhas. O contorno de uma pessoa
# muda de coluna a cada linha.
_MUDANCA_DE_COR = 25
_ALCANCE_DA_DIVISA = 6

# Lateral verde mais larga que isto não passa por faixa sem dúvida.
_FAIXA_MAIS_LARGA = 0.25

# A faixa é desenhada, de cor chapada; o pano verde tem luz e ruído de câmera.
_VARIACAO_DO_CHAPADO = 3


@dataclass(frozen=True)
class LeituraDaRegiao:
    """Os rostos de cada quadro e a parte sem faixa, em frações da largura da região."""

    quadros: list[list[RostoDetectado]]
    livre: tuple[float, float]
    verde_incerto: bool = False
    """Há verde numa lateral que pode ser a faixa ou o fundo atrás da pessoa."""


async def ler_regiao(video: Path, regiao: dict, instantes: list[float]) -> LeituraDaRegiao:
    """Lê os instantes pedidos numa thread: o cv2 é síncrono e prenderia o event loop.

    Levanta `DeteccaoIndisponivel` quando não dá para abrir o vídeo ou ler um quadro.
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
    faixas: list[tuple[float | None, float | None]] = []
    try:
        for segundo in instantes:
            quadro = detector_rosto.ler_quadro(cv2, captura, segundo)
            pedaco = None if quadro is None else quadro[y : y + h, x : x + w]
            if pedaco is None or pedaco.size == 0:
                quadros.append([])
                continue
            quadros.append(detector_rosto.rostos_no_quadro(cv2, cascata, pedaco))
            faixas.append((_medir_faixa(cv2, pedaco), _medir_faixa(cv2, cv2.flip(pedaco, 1))))
    finally:
        captura.release()
    if not faixas:
        # "Rosto em 0 de 12 quadros" diria que alguém olhou, e ninguém olhou.
        raise detector_rosto.DeteccaoIndisponivel(f"nenhum quadro de {video.name} pode ser lido")

    if any(lado is None for par in faixas for lado in par):
        return LeituraDaRegiao(quadros, (0.0, 1.0), verde_incerto=True)
    # O pior quadro manda: a janela é uma só para o trecho inteiro.
    esquerda, direita = (max(lado) for lado in zip(*faixas, strict=True))
    return LeituraDaRegiao(quadros, (esquerda, 1 - direita))


def _medir_faixa(cv2, pedaco) -> float | None:
    """A largura da faixa da live na lateral ESQUERDA, em fração, ou `None` na dúvida.

    Verde na lateral também pode ser o pano atrás da pessoa, e ele não segura a janela.
    O que separa os dois é a divisa: a faixa acaba numa reta de cima a baixo. Isso vale
    mesmo com o pano logo depois dela, desde que os dois verdes sejam diferentes.
    """
    verde = cv2.inRange(cv2.cvtColor(pedaco, cv2.COLOR_BGR2HSV), _VERDE_MIN, _VERDE_MAX)
    e_verde = ((verde > 0).mean(axis=0) >= _COLUNA_DE_FAIXA).tolist()
    largura = len(e_verde)
    colunas = e_verde.index(False) if False in e_verde else largura
    if not colunas:
        return 0.0

    adiante = cv2.absdiff(pedaco[:, _ALCANCE_DA_DIVISA:], pedaco[:, :-_ALCANCE_DA_DIVISA])
    muda = (adiante.max(axis=2) >= _MUDANCA_DE_COR).mean(axis=0)[:colunas]
    divisas = (muda >= _COLUNA_DE_FAIXA).nonzero()[0]
    if len(divisas):
        # A última: antes dela pode haver outra, de um enfeite da própria faixa.
        faixa = (int(divisas[-1]) + 1 + _FOLGA_DA_DIVISA) / largura
        return faixa if faixa <= _FAIXA_MAIS_LARGA else None
    # Sem divisa é o pano. Cor chapada, porém, é de desenho: pode ser uma faixa do mesmo
    # verde do pano, ou uma de borda que não é reta.
    return None if _e_chapada(pedaco[:, 0]) else 0.0


def _e_chapada(coluna) -> bool:
    """Se a cor quase não varia de cima a baixo, na maior parte da coluna."""
    ordenada = coluna.astype(int)
    ordenada.sort(axis=0)
    desvio = abs(coluna.astype(int) - ordenada[len(ordenada) // 2]).max(axis=1)
    return bool((desvio <= _VARIACAO_DO_CHAPADO).mean() >= _COLUNA_DE_FAIXA)
