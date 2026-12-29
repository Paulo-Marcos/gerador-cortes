"""Os capítulos do YouTube na descrição do corte (RN-74).

O capítulo é uma linha da descrição (`01:20 O nó`), no tempo do vídeo. Um trecho removido
antes dele encurta o vídeo, e a linha passa a apontar para outra fala. Por isso cada
capítulo guarda os trechos da live que cobre, e a linha é recalculada deles.

Módulo puro. O texto do operador só muda nas linhas de capítulo.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise

from app.domain.compartilhado.tempo_da_live import Trecho, para_live

# O YouTube ignora a lista inteira se faltar uma destas.
MINIMO_DE_CAPITULOS = 3
DURACAO_MINIMA_SEG = 10

# Menor que isto é sobra de corte: dois capítulos cairiam no mesmo segundo.
_VISIVEL_MINIMO_SEG = 1.0

_TEMPO = r"(?:\d{1,2}:)?\d{1,2}:\d{2}"
# O título leva os espaços do fim, tirados depois: descontá-los aqui custaria o quadrado deles.
_LINHA = re.compile(rf"[ \t]*({_TEMPO})[ \t]+(\S.*)")
_CABECALHOS = (["capítulos"], ["capitulos"])


@dataclass(frozen=True)
class Capitulo:
    inicio_seg: int
    titulo: str


@dataclass(frozen=True)
class CapituloNaLive:
    """O capítulo e os trechos da live que ele cobre, inclusive os que saíram do corte."""

    titulo: str
    live: tuple[Trecho, ...]


@dataclass(frozen=True)
class _LinhaDeCapitulo:
    de: int
    ate: int
    capitulo: Capitulo


# ── O texto ─────────────────────────────────────────────────────────────────


def segundos_do_tempo(tempo: str) -> int | None:
    """`"1:05"` → 65; `None` se não for um tempo."""
    if not re.fullmatch(_TEMPO, tempo.strip(), re.ASCII):
        return None
    total = 0
    for parte in tempo.split(":"):
        total = total * 60 + int(parte)
    return total


def tempo_do_capitulo(segundos: float) -> str:
    """`80` → `"01:20"`; de uma hora em diante, `"01:02:03"`."""
    minutos, seg = divmod(max(0, int(segundos)), 60)
    horas, minutos = divmod(minutos, 60)
    return f"{horas:02d}:{minutos:02d}:{seg:02d}" if horas else f"{minutos:02d}:{seg:02d}"


def capitulos_da_descricao(texto: str) -> list[Capitulo]:
    return [linha.capitulo for linha in _bloco(texto)]


def trocar_capitulos(texto: str, novos: Sequence[Capitulo]) -> str:
    """O texto com a lista nova no lugar da antiga; o resto fica byte a byte."""
    bloco = _bloco(texto)
    if not bloco or not novos or [linha.capitulo for linha in bloco] == list(novos):
        return texto
    como_estava = {linha.capitulo: texto[linha.de : linha.ate] for linha in bloco}
    fim_da_primeira = texto[bloco[0].ate :]
    quebra = texto[bloco[0].ate : bloco[1].de] if len(bloco) > 1 else _quebra(fim_da_primeira)
    linhas = [como_estava.get(c) or f"{tempo_do_capitulo(c.inicio_seg)} {c.titulo}" for c in novos]
    return texto[: bloco[0].de] + quebra.join(linhas) + texto[bloco[-1].ate :]


def por_capitulos(texto: str, novos: Sequence[Capitulo], antes_de: str = "") -> str:
    """`trocar_capitulos`; no texto sem lista, ela entra antes de `antes_de`, ou no fim."""
    if _bloco(texto):
        return trocar_capitulos(texto, novos)
    linhas = (f"{tempo_do_capitulo(c.inicio_seg)} {c.titulo}" for c in novos)
    lista = "\n".join(["Capítulos:", *linhas])
    # O começo basta: a lista das lives do vídeo montado muda de tamanho.
    marco = antes_de.strip().split("\n")[0]
    onde = texto.find(marco) if marco else -1
    if onde < 0:
        return f"{texto.rstrip()}\n\n{lista}"
    return f"{texto[:onde]}{lista}\n\n{texto[onde:]}"


def sem_capitulos(texto: str) -> str:
    """O texto sem lista nenhuma e sem o "Capítulos:" de cima; o resto fica byte a byte."""
    while bloco := _bloco(texto):
        texto = _sem_o_bloco(texto, bloco)
    return texto


def _sem_o_bloco(texto: str, bloco: list[_LinhaDeCapitulo]) -> str:
    antes, depois = texto[: bloco[0].de], texto[bloco[-1].ate :]
    linhas = antes.rstrip().splitlines(keepends=True)
    if linhas and _e_cabecalho(linhas[-1]):
        antes = "".join(linhas[:-1])
    # As linhas em branco dos dois lados da lista virariam um buraco.
    return antes + depois.lstrip("\r\n") if depois.strip() else antes.rstrip()


def _e_cabecalho(linha: str) -> bool:
    return re.findall(r"\w+", linha.lower()) in _CABECALHOS


def _quebra(resto: str) -> str:
    return "\r\n" if resto.startswith("\r\n") else "\n"


def _bloco(texto: str) -> list[_LinhaDeCapitulo]:
    """A lista de capítulos: linhas de tempo seguidas, com ou sem linha em branco entre elas.

    Só vale a que começa em 00:00, como o YouTube exige, ou a que vem sob "Capítulos:". Uma
    agenda ("20:00 Debate") também é uma linha que começa por um tempo, e não é nossa.
    """
    bloco: list[_LinhaDeCapitulo] = []
    sob_o_cabecalho = False
    posicao = 0
    for com_quebra in texto.splitlines(keepends=True):
        de, posicao = posicao, posicao + len(com_quebra)
        linha = com_quebra.rstrip("\r\n")
        achada = _LINHA.fullmatch(linha)
        inicio = segundos_do_tempo(achada[1]) if achada else None
        if achada and inicio is not None and (bloco or sob_o_cabecalho or inicio == 0):
            capitulo = Capitulo(inicio, achada[2].rstrip(" \t"))
            bloco.append(_LinhaDeCapitulo(de, de + len(linha), capitulo))
        elif linha.strip():
            if bloco:
                break
            sob_o_cabecalho = _e_cabecalho(linha)
    return bloco


# ── O que o YouTube aceita ──────────────────────────────────────────────────


def problemas_da_lista(capitulos: Sequence[Capitulo], duracao_seg: float | None) -> list[str]:
    """Por que o YouTube não mostraria estes capítulos; vazio = mostra, ou não há nenhum."""
    if not capitulos:
        return []
    problemas = []
    if len(capitulos) < MINIMO_DE_CAPITULOS:
        problemas.append(f"são {len(capitulos)}, e o YouTube pede ao menos {MINIMO_DE_CAPITULOS}")
    if capitulos[0].inicio_seg != 0:
        problemas.append("o primeiro precisa começar em 00:00")
    if any(depois.inicio_seg <= antes.inicio_seg for antes, depois in pairwise(capitulos)):
        problemas.append("estão fora de ordem")
    if duracao_seg is not None and capitulos[-1].inicio_seg >= duracao_seg:
        problemas.append(f'"{capitulos[-1].titulo}" começa depois do fim do vídeo')
    elif curtos := _curtos(capitulos, duracao_seg):
        nomes = ", ".join(f'"{titulo}"' for titulo in curtos)
        problemas.append(f"{nomes} tem menos de {DURACAO_MINIMA_SEG} segundos")
    return problemas


def _curtos(capitulos: Sequence[Capitulo], duracao_seg: float | None) -> list[str]:
    fins = [float(c.inicio_seg) for c in capitulos[1:]]
    if duracao_seg is not None:
        fins.append(duracao_seg)
    return [
        capitulo.titulo
        for capitulo, fim in zip(capitulos, fins, strict=False)
        if 0 < fim - capitulo.inicio_seg < DURACAO_MINIMA_SEG
    ]


# ── O tempo ─────────────────────────────────────────────────────────────────


def prender_a_live(
    capitulos: Sequence[Capitulo],
    trechos: Sequence[Trecho],
    presos: Sequence[CapituloNaLive] = (),
) -> list[CapituloNaLive]:
    """Os capítulos do vídeo feito de `trechos`, com o que cada um cobre na live.

    `presos` são os de antes. Se a lista é a que eles dão, ficam como estão. Se o operador a
    mudou, a lista dele manda, e dos de antes só ficam os que não aparecem neste vídeo: o
    trecho deles saiu, e eles voltam se ele voltar. Só para lista que `da_para_prender`.
    """
    todos, visiveis = _projetar(presos, trechos), _mostrados(presos, trechos)
    if presos and list(capitulos) in ([c for _, c in todos], [c for _, c in visiveis]):
        return list(presos)
    fim = sum(acaba - comeca for comeca, acaba in trechos)
    # O primeiro cobre desde o começo: é assim que o YouTube o mostra.
    inicios = [0.0, *(float(c.inicio_seg) for c in capitulos[1:]), fim]
    novos = [
        CapituloNaLive(capitulo.titulo, tuple(para_live(de, ate, trechos)))
        for capitulo, (de, ate) in zip(capitulos, pairwise(inicios), strict=False)
    ]
    escritos = {capitulo.titulo for capitulo in capitulos}
    aparecem = {i for i, _ in visiveis} | {i for i, c in todos if c.titulo in escritos}
    return novos + [preso for i, preso in enumerate(presos) if i not in aparecem]


def da_para_prender(capitulos: Sequence[Capitulo], trechos: Sequence[Trecho]) -> bool:
    """Fora de ordem, ou depois do fim, não se sabe que fala cada capítulo cobre."""
    fim = sum(acaba - comeca for comeca, acaba in trechos)
    inicios = [0, *(c.inicio_seg for c in capitulos[1:]), fim]
    return all(antes < depois for antes, depois in pairwise(inicios))


def capitulos_no_video(
    presos: Sequence[CapituloNaLive], trechos: Sequence[Trecho]
) -> list[Capitulo]:
    """Onde os capítulos caem no vídeo feito de `trechos`, na ordem em que tocam."""
    return [capitulo for _, capitulo in _projetar(presos, trechos)]


def capitulos_mostrados(
    presos: Sequence[CapituloNaLive], trechos: Sequence[Trecho], emenda_seg: float = 0.0
) -> list[Capitulo]:
    """`capitulos_no_video` sem os que ficaram com menos de 10 s: um só faz o YouTube ignorar a
    lista inteira. Eles seguem presos à live, e voltam se o trecho deles voltar.

    `emenda_seg` é quanto cada trecho dura a mais no arquivo do que na conta: o render o fecha
    num quadro inteiro, e com dezenas de emendas isso passa de um segundo.
    """
    return [capitulo for _, capitulo in _mostrados(presos, trechos, emenda_seg)]


def _mostrados(
    presos: Sequence[CapituloNaLive], trechos: Sequence[Trecho], emenda_seg: float = 0.0
) -> list[tuple[int, Capitulo]]:
    postos = _projetar(presos, trechos, emenda_seg)
    fim = sum(acaba - comeca + emenda_seg for comeca, acaba in trechos)
    ficam = [postos[i] for i in sem_os_curtos([float(c.inicio_seg) for _, c in postos], fim)]
    return [
        (dono, Capitulo(c.inicio_seg if n else 0, c.titulo)) for n, (dono, c) in enumerate(ficam)
    ]


def sem_os_curtos(inicios: Sequence[float], fim: float) -> list[int]:
    """Quais capítulos ficam: o de menos de 10 s se junta ao anterior, e o primeiro ao seguinte.

    Exemplo:
        >>> sem_os_curtos([0, 30, 34, 60], 100)
        [0, 2, 3]
    """
    ficam = list(range(len(inicios)))
    while ficam:
        bordas = [0.0, *(inicios[i] for i in ficam[1:]), fim]
        duracoes = [ate - de for de, ate in pairwise(bordas)]
        menor = min(range(len(ficam)), key=lambda n: duracoes[n])
        if duracoes[menor] >= DURACAO_MINIMA_SEG:
            break
        del ficam[menor]
    return ficam


def _projetar(
    presos: Sequence[CapituloNaLive], trechos: Sequence[Trecho], emenda_seg: float = 0.0
) -> list[tuple[int, Capitulo]]:
    trocas: list[tuple[int, float]] = []
    acumulado = 0.0
    for comeca, acaba in trechos:
        bordas = {b for preso in presos for par in preso.live for b in par if comeca < b < acaba}
        for de, ate in pairwise([comeca, *sorted(bordas), acaba]):
            dono = _dono(presos, (de + ate) / 2)
            # O que nenhum capítulo cobre segue no que está tocando.
            if dono is not None and (not trocas or trocas[-1][0] != dono):
                trocas.append((dono, acumulado + de - comeca))
        acumulado += acaba - comeca + emenda_seg
    return _sem_sobras(presos, trocas, acumulado)


def _dono(presos: Sequence[CapituloNaLive], instante: float) -> int | None:
    """O capítulo daquele segundo da live; onde dois se cobrem, o trecho mais curto é o mais
    específico (o capítulo que saiu do corte fica dentro do vizinho que o operador esticou)."""
    achados = [
        (acaba - comeca, indice)
        for indice, preso in enumerate(presos)
        for comeca, acaba in preso.live
        if comeca <= instante < acaba
    ]
    return min(achados)[1] if achados else None


def _sem_sobras(
    presos: Sequence[CapituloNaLive], trocas: list[tuple[int, float]], fim: float
) -> list[tuple[int, Capitulo]]:
    postos: list[tuple[int, Capitulo]] = []
    for (dono, inicio), (_, ate) in pairwise([*trocas, (-1, fim)]):
        if ate - inicio < _VISIVEL_MINIMO_SEG or (postos and postos[-1][0] == dono):
            continue
        comeco = int(inicio + 0.001) if postos else 0
        postos.append((dono, Capitulo(comeco, presos[dono].titulo)))
    return postos
