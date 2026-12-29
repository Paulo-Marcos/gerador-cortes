"""Move a imagem do short em relação à voz, no recorte do bruto (RN-88).

O comando do recorte já existe, com palco ou sem; aqui ele ganha outras leituras do bruto,
adiantadas pelo atraso e coladas no quadro ANTES de o short o recortar. Por isso a webcam
anda sozinha também no short sem palco, e a voz continua saindo da primeira leitura.
"""

from __future__ import annotations

from pathlib import Path

from app.infrastructure.render.imagem_adiantada import ImagemAdiantada, planejar_colagens

_QUADRO_DO_BRUTO = "[0:v]"


def mover_a_imagem(
    comando: list[str],
    bruto: Path,
    janela: tuple[float, float],
    pedacos: tuple[ImagemAdiantada, ...],
) -> list[str]:
    """O mesmo comando, com os `pedacos` (no tempo do bruto) mostrando outro instante.

    ``janela`` é o início e o fim do que o comando recorta. Sem pedaço, o comando não muda.
    """
    if not pedacos:
        return comando
    leituras, filtros, movido = planejar_colagens(
        janela, pedacos, primeira_entrada=comando.count("-i")
    )
    entradas = [
        arg
        for busca, duracao in leituras
        for arg in ("-ss", f"{busca:.3f}", "-t", f"{duracao:.3f}", "-i", str(bruto))
    ]
    # As opções de saída começam no `-t`, logo depois da última entrada.
    fim_das_entradas = comando.index("-t")
    saida = comando[fim_das_entradas:]
    return [*comando[:fim_das_entradas], *entradas, *_trocar_a_fonte(saida, filtros, movido)]


def _trocar_a_fonte(saida: list[str], filtros: list[str], movido: str) -> list[str]:
    """As opções de saída com o grafo lendo o quadro movido no lugar do bruto."""
    if "-vf" in saida:
        i = saida.index("-vf")
        grafo = ";".join([*filtros, f"[{movido}]{saida[i + 1]}[v]"])
        mapas = ["-map", "[v]", "-map", "0:a?"]
        return [*saida[:i], "-filter_complex", grafo, *mapas, *saida[i + 2 :]]
    i = saida.index("-filter_complex") + 1
    grafo = saida[i]
    # A entrada pode ser lida quantas vezes se quiser; a saída de um filtro, uma só.
    usos = grafo.count(_QUADRO_DO_BRUTO)
    copias = [f"[q{n}]" for n in range(usos)]
    for copia in copias:
        grafo = grafo.replace(_QUADRO_DO_BRUTO, copia, 1)
    divisao = f"[{movido}]split={usos}{''.join(copias)}"
    return [*saida[:i], ";".join([*filtros, divisao, grafo]), *saida[i + 1 :]]
