"""O arquivo de vídeo de uma passagem guardada para um tema (RN-60, RN-15).

Mora fora da pasta do projeto, que o Limpar varre, e o nome sai do vídeo e do intervalo:
dois temas com o mesmo pedaço da live dividem um arquivo só.

É cópia sem recodificar: leva segundos e não perde qualidade, mas começa no quadro-chave
anterior ao início pedido. Por isso os tempos do arquivo são os da LIVE (`-copyts`): o
instante 01:00:00 da live é o instante 01:00:00 dele, onde quer que ele comece.
"""

from __future__ import annotations

import asyncio
import math
import os
import uuid
from pathlib import Path

from app.core.channel_paths import projetos_dir
from app.infrastructure.ffmpeg_runner import probe_duracao, run_ffmpeg_simple

# Sobra de cada lado. Corrigir a webcam atrasada busca o quadro até 1,5 s fora do intervalo.
_MARGEM_SEG = 2.0
# A live não começa exatamente no zero: o primeiro quadro pode vir um pouco depois.
_ATRASO_DO_COMECO_SEG = 1.0
# No fim da live, imagem e som não acabam no mesmo instante.
_FOLGA_NO_FIM_DA_LIVE_SEG = 2.0


class CopiaIncompleta(Exception):
    """O arquivo não tem o intervalo inteiro, com imagem e som."""


def caminho(video_id: str, inicio_seg: float, fim_seg: float) -> Path:
    nome = f"{video_id}_{round(inicio_seg * 1000)}_{round(fim_seg * 1000)}.mkv"
    return projetos_dir() / "_passagens" / nome


async def copiar(original: Path, destino: Path, inicio_seg: float, fim_seg: float) -> None:
    """Copia o intervalo do original; `destino` só passa a existir inteiro e conferido.

    Quem já tem uma cópia boa não a refaz. Em qualquer falha levanta, sem deixar resto e
    sem tocar na cópia que houvesse.
    """
    if await esta_inteira(destino, inicio_seg, fim_seg):
        return

    duracao = await probe_duracao(original)
    if duracao is None or fim_seg > duracao + _FOLGA_NO_FIM_DA_LIVE_SEG:
        raise CopiaIncompleta("o vídeo da live no disco não chega ao fim da passagem")
    fim_exigido = min(fim_seg, duracao - _FOLGA_NO_FIM_DA_LIVE_SEG)
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial = destino.with_name(f"{destino.stem}.{uuid.uuid4().hex}.parcial")
    try:
        await run_ffmpeg_simple(_comando(original, parcial, inicio_seg, fim_seg), label="passagem")
        await _conferir(parcial, inicio_seg, fim_exigido)
        await asyncio.to_thread(_gravar_no_disco, parcial)
        os.replace(parcial, destino)
    finally:
        parcial.unlink(missing_ok=True)


async def esta_inteira(arquivo: Path, inicio_seg: float, fim_seg: float) -> bool:
    """Se a cópia existe e não estragou no disco."""
    if not arquivo.is_file():
        return False
    try:
        await _conferir(arquivo, inicio_seg, fim_seg - _FOLGA_NO_FIM_DA_LIVE_SEG)
    except (CopiaIncompleta, RuntimeError):
        return False
    return True


def _comando(original: Path, saida: Path, inicio_seg: float, fim_seg: float) -> list[str]:
    return [
        *("ffmpeg", "-v", "error", "-nostdin", "-y"),
        *("-ss", f"{max(0.0, inicio_seg - _MARGEM_SEG):.3f}"),
        *("-to", f"{fim_seg + _MARGEM_SEG:.3f}"),
        *("-copyts", "-i", str(original)),
        *("-map", "0:v:0", "-map", "0:a:0", "-c", "copy", "-f", "matroska", str(saida)),
    ]


async def _conferir(arquivo: Path, inicio_seg: float, fim_seg: float) -> None:
    """Lê o arquivo inteiro: imagem e som cobrem do início ao fim, no tempo da live."""
    lido = await run_ffmpeg_simple(
        [
            *("ffprobe", "-v", "error", "-show_entries", "packet=codec_type,pts_time"),
            *("-of", "csv=p=0", str(arquivo)),
        ],
        label="passagem-conferencia",
        capture_output=True,
    )
    bordas = {"video": (math.inf, -math.inf), "audio": (math.inf, -math.inf)}
    for linha in lido.stdout.splitlines():
        tipo, instante, *_ = [*linha.split(","), ""]
        if tipo in bordas and instante not in ("", "N/A"):
            primeiro, ultimo = bordas[tipo]
            bordas[tipo] = (min(primeiro, float(instante)), max(ultimo, float(instante)))
    comeco = max(inicio_seg, _ATRASO_DO_COMECO_SEG)
    if any(primeiro > comeco or ultimo < fim_seg for primeiro, ultimo in bordas.values()):
        raise CopiaIncompleta("a cópia não ficou com a passagem inteira")


def _gravar_no_disco(arquivo: Path) -> None:
    # O original sai logo depois: a cópia não pode estar só na memória do sistema.
    # Numa thread (D-645): descarregar GB no disco pararia todas as telas.
    with arquivo.open("rb+") as aberto:
        os.fsync(aberto.fileno())
