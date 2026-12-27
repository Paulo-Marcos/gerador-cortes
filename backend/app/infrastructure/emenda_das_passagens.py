"""Emendar passagens de lives diferentes num vídeo só (RN-69).

As lives vêm com tamanho, quadros por segundo e som diferentes, e emendar arquivos assim
quebra a imagem ou desliza a voz. Cada passagem é recodificada para o mesmo formato, com a
quantidade exata de quadros e de amostras que a duração dela pede, e só então se junta.

O som fica sem compressão até a última etapa: comprimir passagem por passagem somaria um
silêncio de codificador em cada emenda.
"""

from __future__ import annotations

import asyncio
import os
import re
import shutil
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from app.infrastructure.ffmpeg_runner import probe_duracao, run_ffmpeg_simple
from app.infrastructure.render.ffmpeg_basic import FILTRO_AUDIO_SEM_LACUNAS
from app.infrastructure.render.imagem_adiantada import ImagemAdiantada, planejar_colagens

LARGURA, ALTURA, QUADROS_POR_SEGUNDO, TAXA_DO_SOM = 1920, 1080, 30, 48000

# O bruto e o render ainda recodificam isto: a perda daqui não pode aparecer lá.
_QUALIDADE = ("-preset", "veryfast", "-crf", "17")
# Some com o estalo da emenda, e é curto demais para se ouvir.
_FADE_SEG = 0.01
# No fim da live, imagem e som não acabam juntos: o último quadro segura o que faltar.
_QUADRO_SEGURADO_SEG = 3
# Folgado para tela cheia de movimento: as partes e o vídeo existem ao mesmo tempo.
_BYTES_POR_SEGUNDO = 2 * 2_500_000
_SOBRA_NO_DISCO = 1_000_000_000
# Uma passagem parada não prende a fila de render: 20x a duração dela, e nunca menos de 10 min.
_PRAZO_MINIMO_SEG, _PRAZO_POR_SEGUNDO = 600, 20
_DIFERENCA_ACEITA_SEG = 0.2
_PASTA_DAS_PARTES = "_montando_"
_OLHAR_A_CADA_SEG = 1.0


class SemEspaco(Exception):
    """O disco não comporta o vídeo. A mensagem é para o operador."""


class EmendaIncompleta(Exception):
    """O vídeo emendado não ficou com a duração que devia."""


class PassagemIlegivel(Exception):
    """O ffmpeg não leu a passagem que está em `posicao` na lista."""

    def __init__(self, posicao: int, causa: str) -> None:
        super().__init__(causa)
        self.posicao = posicao


@dataclass(frozen=True)
class Espaco:
    """Em bytes: o que a montagem pede livre no disco, e o que há."""

    preciso: int
    livre: int


@dataclass(frozen=True)
class Pedaco:
    fonte: Path
    # No tempo da live.
    inicio_seg: float
    duracao_seg: float
    # Onde a webcam atrasada é trocada pelo quadro certo (RN-56).
    imagens: tuple[ImagemAdiantada, ...] = ()


async def emendar(
    pedacos: Sequence[Pedaco],
    destino: Path,
    ao_avancar: Callable[[float], None] = lambda _parte: None,
) -> None:
    """Grava o vídeo; `destino` só passa a existir inteiro e conferido.

    `ao_avancar` recebe de 0 a 1. Em qualquer falha levanta, sem deixar resto.
    """
    total = sum(p.duracao_seg for p in pedacos)
    destino.parent.mkdir(parents=True, exist_ok=True)
    await asyncio.to_thread(_recolher_sobras, destino.parent)
    _exigir_espaco(destino.parent, total)
    pasta = destino.parent / f"{_PASTA_DAS_PARTES}{uuid.uuid4().hex}"
    pasta.mkdir()
    try:
        partes, feito = [], 0.0
        for i, pedaco in enumerate(pedacos):
            parte = pasta / f"parte_{i:03d}.mkv"
            try:
                await _rodar(
                    _comando_da_parte(pedaco, parte),
                    pedaco.duracao_seg,
                    # A junção, no fim, é quase só cópia.
                    lambda seg, antes=feito: ao_avancar(0.95 * (antes + seg) / total),
                )
            except RuntimeError as erro:
                raise PassagemIlegivel(i, str(erro)) from erro
            partes.append(parte)
            feito += pedaco.duracao_seg
            ao_avancar(0.95 * feito / total)
        lista, inteiro = pasta / "lista.txt", pasta / "inteiro.mkv"
        lista.write_text("".join(f"file '{p.name}'\n" for p in partes), encoding="utf-8")
        await _rodar(_comando_da_juncao(lista, inteiro), total)
        await _conferir(inteiro, total)
        os.replace(inteiro, destino)
        ao_avancar(1.0)
    finally:
        await asyncio.to_thread(shutil.rmtree, pasta, ignore_errors=True)


def _recolher_sobras(pasta: Path) -> None:
    # O app encerrado à força não passa pelo `finally`: as partes ficariam ocupando o disco.
    for sobra in pasta.glob(f"{_PASTA_DAS_PARTES}*"):
        shutil.rmtree(sobra, ignore_errors=True)


def _exigir_espaco(pasta: Path, segundos: float) -> None:
    espaco = conferir_espaco(pasta, segundos)
    if espaco.livre < espaco.preciso:
        raise SemEspaco(
            f"Falta espaço em disco para montar o vídeo: precisa de {_em_gb(espaco.preciso)} GB livres "
            f"enquanto monta, e há {_em_gb(espaco.livre)} GB."
        )


def conferir_espaco(pasta: Path, segundos: float) -> Espaco:
    return Espaco(int(segundos * _BYTES_POR_SEGUNDO) + _SOBRA_NO_DISCO, _livre_no_disco(pasta))


def _livre_no_disco(pasta: Path) -> int:
    return shutil.disk_usage(pasta).free


def _em_gb(tamanho: float) -> str:
    return f"{tamanho / 1_000_000_000:.1f}".replace(".", ",")


async def _rodar(
    cmd: list[str], segundos: float, ao_avancar: Callable[[float], None] | None = None
) -> None:
    """`cmd` termina no arquivo de saída; `ao_avancar` recebe os segundos já gravados."""
    prazo = max(_PRAZO_MINIMO_SEG, segundos * _PRAZO_POR_SEGUNDO)
    if ao_avancar is None:
        await run_ffmpeg_simple(cmd, label="montagem", timeout=prazo)
        return
    andamento = Path(f"{cmd[-1]}.andamento")
    acompanhar = asyncio.create_task(_acompanhar(andamento, segundos, ao_avancar))
    try:
        await run_ffmpeg_simple(
            [cmd[0], "-progress", str(andamento), *cmd[1:]], label="montagem", timeout=prazo
        )
    finally:
        acompanhar.cancel()


async def _acompanhar(
    andamento: Path, segundos: float, ao_avancar: Callable[[float], None]
) -> None:
    while True:
        await asyncio.sleep(_OLHAR_A_CADA_SEG)
        try:
            escrito = andamento.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue  # o ffmpeg ainda não o criou
        if instantes := re.findall(r"out_time_us=(\d+)", escrito):
            # O maior, e não o último: o ffmpeg às vezes informa um tempo menor que o anterior,
            # e o número pode ser lido pela metade.
            ao_avancar(min(max(map(int, instantes)) / 1_000_000, segundos))


def _comando_da_parte(pedaco: Pedaco, saida: Path) -> list[str]:
    inicio, duracao = pedaco.inicio_seg, pedaco.duracao_seg
    leituras, filtros, imagem = planejar_colagens((inicio, inicio + duracao), pedaco.imagens)
    quadros = round(duracao * QUADROS_POR_SEGUNDO)
    filtros = [
        *filtros,
        f"[{imagem}]scale={LARGURA}:{ALTURA}:force_original_aspect_ratio=decrease,"
        f"pad={LARGURA}:{ALTURA}:(ow-iw)/2:(oh-ih)/2,setsar=1,"
        f"fps={QUADROS_POR_SEGUNDO}:start_time=0,"
        f"tpad=stop_mode=clone:stop_duration={_QUADRO_SEGURADO_SEG},"
        f"trim=end_frame={quadros},format=yuv420p[imagem]",
        f"[0:a:0]aresample={TAXA_DO_SOM},{FILTRO_AUDIO_SEM_LACUNAS},"
        f"aformat=sample_fmts=s16:channel_layouts=stereo,"
        f"apad=whole_dur={duracao:.3f},atrim=end={duracao:.3f},"
        f"afade=t=in:d={_FADE_SEG},afade=t=out:st={duracao - _FADE_SEG:.3f}:d={_FADE_SEG}[som]",
    ]
    # O instante é o escrito no arquivo. Sem isto o `-ss` conta a partir do começo dele, e a
    # cópia guardada da passagem começa no meio da live.
    relogio = ("-seek_timestamp", "1")
    entradas = [(inicio, duracao + _QUADRO_SEGURADO_SEG), *leituras]
    return [
        *("ffmpeg", "-v", "error", "-nostdin", "-y"),
        *(
            argumento
            for busca, quanto in entradas
            for argumento in (
                *relogio,
                *("-ss", f"{busca:.3f}", "-t", f"{quanto:.3f}", "-i", str(pedaco.fonte)),
            )
        ),
        *("-filter_complex", ";".join(filtros), "-map", "[imagem]", "-map", "[som]"),
        *("-c:v", "libx264", *_QUALIDADE, "-g", str(2 * QUADROS_POR_SEGUNDO)),
        *("-c:a", "pcm_s16le", "-f", "matroska", str(saida)),
    ]


def _comando_da_juncao(lista: Path, saida: Path) -> list[str]:
    return [
        *("ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "concat", "-safe", "0"),
        *("-i", str(lista), "-map", "0:v:0", "-map", "0:a:0", "-c:v", "copy"),
        *("-c:a", "aac", "-b:a", "256k", "-f", "matroska", str(saida)),
    ]


async def _conferir(video: Path, esperada: float) -> None:
    duracao = await probe_duracao(video)
    if duracao is None or abs(duracao - esperada) > _DIFERENCA_ACEITA_SEG:
        raise EmendaIncompleta(f"o vídeo ficou com {duracao} s, e devia ter {esperada:.1f} s")
