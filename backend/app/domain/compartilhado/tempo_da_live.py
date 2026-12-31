"""A conta entre o tempo do bruto e o da live (RN-72, RN-73).

O bruto é a live sem os trechos removidos: o mesmo segundo muda de fala quando o bruto é
gerado de novo com outros trechos. O que foi marcado nele, a região de layout e a janela do
short, vai do bruto antigo para a live e da live para o bruto novo por aqui.

Módulo puro. Trecho é `(início, fim)` na live, na ordem em que toca no bruto.
"""

from __future__ import annotations

from collections.abc import Sequence
from itertools import accumulate

Trecho = tuple[float, float]

# Sobra menor que isto não é cena, é um piscar (o limiar das micro-fatias do bruto).
_VISIVEL_MINIMO_SEG = 0.1
# O bruto é cortado em quadros inteiros (RN-81): a borda dele fica a menos que isto da edição.
UM_QUADRO_SEG = 0.05
# Os tempos têm três casas: abaixo disto, duas bordas são a mesma.
_FOLGA_SEG = 0.0015
# Duas listas de trechos: acima disto é mudança de verdade.
_MESMA_BORDA_SEG = 0.01


def para_live(inicio: float, fim: float, trechos: Sequence[Trecho]) -> list[Trecho]:
    """Os intervalos da live que tocam entre `inicio` e `fim` do bruto.

    O pedaço que já tinha saído do meio da região faz parte dela: se voltar, volta no
    mesmo layout. O que toca em outro ponto do corte (bloco movido) não faz.

    Exemplo:
        >>> para_live(5, 15, [(100.0, 110.0), (120.0, 140.0)])
        [(105.0, 125.0)]
    """
    pedacos = _pedacos(inicio, fim, trechos)
    acumulado = sum(acaba - comeca for comeca, acaba in trechos)
    if trechos and fim - acumulado > _FOLGA_SEG:
        # A região que passa do fim do bruto continua passando.
        fim_da_live = trechos[-1][1]
        alem = (fim_da_live + max(inicio - acumulado, 0.0), fim_da_live + fim - acumulado)
        if not _toca(alem, trechos):
            pedacos.append(alem)
    return [(round(i, 3), round(f, 3)) for i, f in _fechar_os_vaos(pedacos, trechos)]


def tocado(inicio: float, fim: float, trechos: Sequence[Trecho]) -> list[Trecho]:
    """Só o que toca de verdade entre `inicio` e `fim`, sem o que já tinha saído do meio.

    Exemplo:
        >>> tocado(5, 15, [(100.0, 110.0), (120.0, 140.0)])
        [(105.0, 110.0), (120.0, 125.0)]
    """
    return [(round(i, 3), round(f, 3)) for i, f in _pedacos(inicio, fim, trechos)]


def instante_na_live(seg: float, trechos: Sequence[Trecho]) -> float | None:
    """O ponto da live que toca aos `seg` do vídeo feito de `trechos`; `None` = não se sabe.

    Exemplo:
        >>> instante_na_live(12, [(100.0, 110.0), (120.0, 140.0)])
        122.0
    """
    ponto, acumulado = None, 0.0
    for comeca, acaba in trechos:
        if ponto is not None and seg < acumulado:
            break
        # Depois do fim, o último quadro.
        ponto = round(min(comeca + max(seg - acumulado, 0.0), acaba), 3)
        acumulado += acaba - comeca
    return ponto


def instante_no_bruto(live: float, trechos: Sequence[Trecho]) -> float | None:
    """O segundo do bruto feito de `trechos` em que toca o ponto `live`; `None` = saiu dele.

    A volta de `instante_na_live`. Na emenda, o ponto é do trecho que começa; no fim de um
    trecho que não emenda em nada, é do último quadro dele.

    Exemplo:
        >>> instante_no_bruto(122.0, [(100.0, 110.0), (120.0, 140.0)])
        12.0
        >>> instante_no_bruto(115.0, [(100.0, 110.0), (120.0, 140.0)]) is None
        True
    """
    no_fim, acumulado = None, 0.0
    for comeca, acaba in trechos:
        if comeca - _FOLGA_SEG <= live < acaba - _FOLGA_SEG:
            return round(acumulado + max(live - comeca, 0.0), 3)
        acumulado += acaba - comeca
        if abs(live - acaba) <= _FOLGA_SEG:
            no_fim = round(acumulado, 3)
    return no_fim


def mesmos_trechos(uns: Sequence[Trecho], outros: Sequence[Trecho]) -> bool:
    """As duas listas dão o mesmo vídeo, segundo a segundo? Abaixo de 0,01 s é arredondamento."""
    return len(uns) == len(outros) and all(
        abs(a - c) <= _MESMA_BORDA_SEG and abs(b - d) <= _MESMA_BORDA_SEG
        for (a, b), (c, d) in zip(uns, outros, strict=True)
    )


def para_bruto(live: Sequence[Trecho], trechos: Sequence[Trecho]) -> list[Trecho]:
    """Onde os intervalos da live tocam no bruto feito de `trechos`.

    Exemplo:
        >>> para_bruto([(105.0, 125.0)], [(100.0, 110.0), (120.0, 140.0)])
        [(5.0, 15.0)]
    """
    achados: list[Trecho] = []
    acumulado = 0.0
    for comeca, acaba in trechos:
        for ini, fim in live:
            de, ate = max(ini, comeca), min(fim, acaba)
            if ate > de:
                achados.append((acumulado + de - comeca, acumulado + ate - comeca))
        acumulado += acaba - comeca
    juntos: list[Trecho] = []
    for ini, fim in sorted(achados):
        if juntos and ini - juntos[-1][1] <= _FOLGA_SEG:
            juntos[-1] = (juntos[-1][0], max(fim, juntos[-1][1]))
        else:
            juntos.append((ini, fim))
    return [(round(i, 3), round(f, 3)) for i, f in juntos if f - i >= _VISIVEL_MINIMO_SEG]


def encostar_nas_emendas(
    postas: Sequence[Sequence[Trecho]], trechos: Sequence[Trecho]
) -> list[list[Trecho]]:
    """O que ia até a emenda do bruto continua indo até ela, e o que a cruzava segue inteiro.

    `postas` são os intervalos de cada marcação (a região, a fatia do short) no bruto feito de
    `trechos`. O trecho cortado em quadros inteiros pode começar ou acabar um quadro além dela:
    esse quadro piscaria com outro layout, ou partiria em duas a marcação que cruza a emenda de
    dois blocos. Onde outra marcação já cobre o vão, nada muda: duas regiões sobrepostas
    tirariam a grade do caminho de pouca memória (ADR-0014).

    Exemplo:
        >>> encostar_nas_emendas([[(5.0, 9.98), (10.01, 15.0)]], [(200.0, 210.0), (100.0, 110.0)])
        [[(5.0, 15.0)]]
    """
    emendas = [round(e, 3) for e in (0.0, *accumulate(fim - ini for ini, fim in trechos))]
    todas = [posta for lista in postas for posta in lista]

    def livre(de: float, ate: float) -> bool:
        return 0 < ate - de <= UM_QUADRO_SEG and not any(
            min(fim, ate) > max(ini, de) for ini, fim in todas
        )

    encostadas: list[list[Trecho]] = []
    for lista in postas:
        juntas: list[Trecho] = []
        for ini, fim in lista:
            de = next((e for e in emendas if livre(e, ini)), ini)
            ate = next((e for e in emendas if livre(fim, e)), fim)
            if juntas and abs(de - juntas[-1][1]) <= _FOLGA_SEG:
                juntas[-1] = (juntas[-1][0], ate)
            else:
                juntas.append((de, ate))
        encostadas.append(juntas)
    return encostadas


def _pedacos(inicio: float, fim: float, trechos: Sequence[Trecho]) -> list[Trecho]:
    pedacos: list[Trecho] = []
    acumulado = 0.0
    for comeca, acaba in trechos:
        de = max(inicio, acumulado)
        ate = min(fim, acumulado + acaba - comeca)
        if ate - de > _FOLGA_SEG:
            pedacos.append((comeca + de - acumulado, comeca + ate - acumulado))
        acumulado += acaba - comeca
    return pedacos


def _toca(intervalo: Trecho, trechos: Sequence[Trecho]) -> bool:
    ini, fim = intervalo
    return any(min(fim, f) - max(ini, i) > _FOLGA_SEG for i, f in trechos)


def _fechar_os_vaos(pedacos: list[Trecho], trechos: Sequence[Trecho]) -> list[Trecho]:
    juntos: list[Trecho] = []
    for ini, fim in pedacos:
        if juntos and ini >= juntos[-1][1] and not _toca((juntos[-1][1], ini), trechos):
            juntos[-1] = (juntos[-1][0], fim)
        else:
            juntos.append((ini, fim))
    return juntos
