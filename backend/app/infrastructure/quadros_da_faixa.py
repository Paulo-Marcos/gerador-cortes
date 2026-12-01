"""O ffmpeg que monta o sprite da filmstrip do editor (D-1159).

Uma janela de 40 min de 1080p decodificada quadro a quadro custaria minutos para
guardar 240 miniaturas. O comando evita as duas partes caras:

- salta para a janela pelo índice (`-ss` e `-t` antes do `-i`), sem ler a live do
  começo;
- lê só os quadros-chave (`-skip_frame nokey`): o decodificador nem abre os outros.

Medido numa janela de 150 s de 1080p: 1,7 s só com quadros-chave, 4,2 s decodificando
tudo. O preço é a precisão: o quadro mostrado é o quadro-chave mais perto do instante,
e a live tem um a cada 2 s, o passo mínimo do plano (`domain/corte/faixa_de_quadros`).
"""

from __future__ import annotations

import os
import time
from pathlib import Path

from app.infrastructure.ffmpeg_runner import run_ffmpeg

# A janela de 40 min leva uns segundos; 10 min só existe para um ffmpeg pendurado
# (live ainda sendo escrita, arquivo corrompido) não prender o pedido para sempre.
TIMEOUT_DA_FAIXA_SEG = 600
# Qualidade do JPEG (2 = melhor, 31 = pior): miniatura de 40 px não pede mais.
_QUALIDADE_JPEG = "5"


def montar_comando_da_faixa(
    *,
    video: str,
    inicio_seg: float,
    duracao_seg: float,
    quantidade: int,
    largura: int,
    altura: int,
    destino: str,
) -> list[str]:
    """O comando que tira `quantidade` quadros da janela e os põe em fila numa imagem."""
    quadro = (
        f"scale={largura}:{altura}:force_original_aspect_ratio=decrease,"
        f"pad={largura}:{altura}:(ow-iw)/2:(oh-ih)/2"
    )
    filtro = f"fps=fps={quantidade}/{round(duracao_seg, 3)},{quadro},tile={quantidade}x1"
    return [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-skip_frame",
        "nokey",
        "-ss",
        str(round(inicio_seg, 3)),
        "-t",
        str(round(duracao_seg, 3)),
        "-i",
        video,
        "-an",
        "-sn",
        "-dn",
        "-vf",
        filtro,
        "-frames:v",
        "1",
        "-q:v",
        _QUALIDADE_JPEG,
        destino,
    ]


async def extrair_faixa_de_quadros(
    video: str,
    inicio_seg: float,
    duracao_seg: float,
    *,
    quantidade: int,
    largura: int,
    altura: int,
    destino: Path,
) -> None:
    """Grava o sprite em `destino`, num temporário promovido só quando fica pronto.

    O ffmpeg roda fora do event loop (`run_ffmpeg`, em thread no Windows) e com
    limite de tempo. Falhou: levanta `RuntimeError` com o fim do stderr e não deixa
    sprite pela metade para o próximo pedido achar.
    """
    temporario = destino.with_name(f"{destino.stem}.{time.time_ns()}.tmp.jpg")
    cmd = montar_comando_da_faixa(
        video=video,
        inicio_seg=inicio_seg,
        duracao_seg=duracao_seg,
        quantidade=quantidade,
        largura=largura,
        altura=altura,
        destino=str(temporario),
    )
    resultado = await run_ffmpeg(cmd, label="ffmpeg_faixa_de_quadros", timeout=TIMEOUT_DA_FAIXA_SEG)
    if resultado.returncode != 0 or not temporario.is_file():
        temporario.unlink(missing_ok=True)
        raise RuntimeError(f"O ffmpeg não montou a faixa de quadros: {resultado.stderr_tail}")
    os.replace(temporario, destino)
