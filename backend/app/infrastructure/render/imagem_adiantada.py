"""O trecho do bruto em que partes da imagem vêm de outro instante da fonte (RN-64).

O trecho continua sendo UM corte: a voz sai inteira da primeira leitura da fonte, sem
emenda, e o total de quadros é o de sempre. Cada pedaço ajustado é outra leitura da mesma
fonte, adiantada (ou atrasada) pelo atraso dele e colada por cima só entre as suas bordas.
Dividir o trecho na borda da parte abriria uma emenda de voz no meio da fala e somaria
um arredondamento de quadro por divisão.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.domain.compartilhado.time_convert import seg_to_hms

# Quanto a leitura começa antes: tem de já haver imagem no primeiro quadro do pedaço.
RECUO_MS = 100
# Mais que o arredondamento do MKV (1 ms por entrada) e que a diferença dos 29,97 fps
# (1,5 ms no maior atraso medido); bem menos que meio quadro a 60 fps (8,3 ms).
FOLGA_MS = 5
# Sobra no fim da leitura, para o último quadro do pedaço não faltar.
_SOBRA_SEG = 0.2

Caixa = tuple[int, int, int, int]


@dataclass(frozen=True)
class ImagemAdiantada:
    """De `inicio_seg` a `fim_seg` (tempo da live), o que aparece é `t + atraso`.

    ``caixa_px`` é o retângulo que muda (x, y, largura, altura, em pixels pares);
    ``None`` é o quadro inteiro.
    """

    inicio_seg: float
    fim_seg: float
    atraso_ms: int
    caixa_px: Caixa | None


def montar_corte_com_imagem_adiantada(
    video: Path, trecho: tuple[float, float], saida: Path, pedacos: tuple[ImagemAdiantada, ...]
) -> str:
    """O comando de corte do trecho, com os pedaços ajustados colados por cima.

    Fora das bordas a imagem colada vai para além da direita do quadro (``W``). A opção
    ``enable`` do overlay não serve: ela olha o quadro seguinte da base, e o último quadro
    do pedaço saía sem correção.

    A fonte entra uma vez por pedaço, e o caminho dela repetido estourava os 8191 caracteres
    que o `cmd` aceita por linha do `.bat`. Por isso o comando entra na pasta da fonte e a
    chama só pelo nome.

    ``eof_action=pass``: onde falta fonte (antes do zero ou depois do fim da live) vale o
    quadro original.
    """
    inicio, fim = trecho
    leituras, filtros, base = planejar_colagens(trecho, pedacos)
    entradas = [
        f'-fflags +genpts -ss {seg_to_hms(busca)} -t {duracao:.3f} -i "{video.name}"'
        for busca, duracao in leituras
    ]
    return (
        f'pushd "{video.parent}" && ffmpeg -y -nostdin '
        f'-fflags +genpts -ss {seg_to_hms(inicio)} -i "{video.name}" {" ".join(entradas)} '
        f"-t {seg_to_hms(fim - inicio)} "
        f'-filter_complex "{";".join(filtros)}" -map "[{base}]" -map 0:a:0 '
        f"-c:v libx264 -preset ultrafast -fps_mode cfr -c:a pcm_s16le "
        f"-avoid_negative_ts make_zero "
        f'"{saida}" && popd'
    )


def planejar_colagens(
    trecho: tuple[float, float],
    pedacos: tuple[ImagemAdiantada, ...],
    *,
    primeira_entrada: int = 1,
) -> tuple[list[tuple[float, float]], list[str], str]:
    """As leituras extras da fonte (de onde e quanto), os filtros e o nome da imagem pronta.

    As leituras são as entradas do comando a partir de `primeira_entrada`; a 0 é a fonte a
    partir do trecho.
    """
    inicio, _ = trecho
    leituras, filtros, base = [], [], "0:v"
    for n, (caixa, atraso_ms, janelas) in enumerate(_agrupar(pedacos), primeira_entrada):
        # O gancho pode repetir um pedaço de outro trecho: quem começa por último acaba antes.
        comeco, termino = janelas[0][0] - inicio, max(fim for _, fim in janelas) - inicio
        busca = max(0.0, inicio + comeco + (atraso_ms - RECUO_MS) / 1000)
        # Negativo quando nem o fim do pedaço tem fonte (parte adiantada no zero da live).
        leituras.append((busca, max(0.1, inicio + termino + atraso_ms / 1000 - busca + _SOBRA_SEG)))
        # O quadro lido em `busca` pertence ao instante `busca - atraso` da live.
        desloca = busca - atraso_ms / 1000 - inicio - FOLGA_MS / 1000
        recorte, x, y = "", 0, 0
        if caixa:
            x, y, w, h = caixa
            recorte = f",crop={w}:{h}:{x}:{y}"
        quando = "+".join(f"gte(t,{a - inicio:.3f})*lt(t,{b - inicio:.3f})" for a, b in janelas)
        filtros.append(f"[{n}:v]setpts=PTS+({desloca:.3f})/TB{recorte}[a{n}]")
        filtros.append(f"[{base}][a{n}]overlay='if({quando},{x},W)':{y}:eof_action=pass[v{n}]")
        base = f"v{n}"
    return leituras, filtros, base


def _agrupar(
    pedacos: tuple[ImagemAdiantada, ...],
) -> list[tuple[Caixa | None, int, list[tuple[float, float]]]]:
    """Uma leitura por (retângulo, atraso): a correção automática, partida em volta das
    partes do operador, segue sendo uma leitura só."""
    grupos: dict[tuple[Caixa | None, int], list[tuple[float, float]]] = {}
    for p in sorted(pedacos, key=lambda p: p.inicio_seg):
        grupos.setdefault((p.caixa_px, p.atraso_ms), []).append((p.inicio_seg, p.fim_seg))
    return [(caixa, atraso, janelas) for (caixa, atraso), janelas in grupos.items()]
