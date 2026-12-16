"""O áudio da live em pedaços, cortados no silêncio (RN-49, D-1292).

O faster-whisper calcula o espectrograma de tudo o que recebe de uma vez: com a live
inteira, a memória cresce com a duração. Em pedaços ela fica do tamanho de um.

O corte cai no trecho mais silencioso do fim do pedaço, e não num tempo fixo: partir
uma palavra ao meio estraga o texto dos dois lados.
"""

import wave
from collections.abc import Iterator
from dataclasses import dataclass

import numpy as np

TAXA = 16000
# Medido em 16/12/2026 com o modelo small: pico de 0,72 GB residentes com 5 min e de
# 0,98 GB com 10 min, sem diferença no texto acima do ruído entre duas rodadas.
PEDACO_SEG = 300
# Onde se procura o silêncio do corte. Numa live há uma pausa entre palavras a cada
# poucos segundos; com 30 s a busca também passa por uma música curta.
BUSCA_DO_SILENCIO_SEG = 30
_SILENCIO_SEG = 0.5
_PASSO_DA_BUSCA_SEG = 0.01
_ESCALA_PCM16 = 32768.0


@dataclass(frozen=True)
class Pedaco:
    inicio_seg: float
    duracao_seg: float
    amostras: np.ndarray


def duracao_seg(audio: wave.Wave_read) -> float:
    return audio.getnframes() / TAXA


def em_pedacos(audio: wave.Wave_read) -> Iterator[Pedaco]:
    """Os pedaços em ordem, sem sobra nem repetição; só um fica na memória por vez."""
    total = audio.getnframes()
    inicio = 0
    while inicio < total:
        amostras = _ler(audio, inicio, PEDACO_SEG * TAXA)
        if inicio + len(amostras) < total:
            amostras = amostras[: _corte_no_silencio(amostras)]
        yield Pedaco(inicio / TAXA, len(amostras) / TAXA, amostras)
        inicio += len(amostras)


def _ler(audio: wave.Wave_read, inicio: int, quantas: int) -> np.ndarray:
    """As amostras como float32 em [-1, 1], que o modelo aceita direto."""
    audio.setpos(inicio)
    return np.frombuffer(audio.readframes(quantas), dtype=np.int16).astype(np.float32) / (
        _ESCALA_PCM16
    )


def _corte_no_silencio(amostras: np.ndarray) -> int:
    """A amostra no meio do trecho de menor energia do fim do pedaço."""
    busca = int(BUSCA_DO_SILENCIO_SEG * TAXA)
    silencio = int(_SILENCIO_SEG * TAXA)
    passo = int(_PASSO_DA_BUSCA_SEG * TAXA)
    cauda = amostras[-busca:].astype(np.float64)
    acumulada = np.concatenate([[0.0], np.cumsum(cauda**2)])
    energia = acumulada[silencio::passo] - acumulada[:-silencio:passo]
    return len(amostras) - len(cauda) + int(energia.argmin()) * passo + silencio // 2
