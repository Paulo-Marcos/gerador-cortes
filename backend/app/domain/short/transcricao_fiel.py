"""Domínio puro da transcrição fiel — palavras com tempo (D-461).

Legenda de short é o oposto de legenda de vídeo longo: 85% das visualizações
acontecem no mudo, então o texto NÃO é acessibilidade, é o conteúdo. Isso muda
duas exigências:

  - o timing precisa ser POR PALAVRA (o realce acompanha quem fala);
  - a grafia precisa estar certa (erro de auto-legenda vira erro na tela).

Este módulo define o contrato — `Palavra` — e sabe montá-lo a partir de
QUALQUER fonte: o ASR local (grafia melhor) ou a auto-legenda do YouTube que o
`json3_parser` já entrega. Quem consome não precisa saber de onde veio.

Sem I/O: a escolha da fonte vive no serviço, o modelo pesado na infraestrutura.
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from itertools import accumulate

# Quando a fonte não informa o fim da palavra (o json3 só traz o início), este é
# o fôlego que damos à última de cada bloco. Palavra falada raramente passa
# disso, e um valor curto evita que o realce fique preso no fim da frase.
_DURACAO_PADRAO_SEG = 0.4


@dataclass(frozen=True)
class Palavra:
    """Uma palavra e a janela em que ela é falada, na timeline do bruto."""

    texto: str
    inicio_seg: float
    fim_seg: float

    @property
    def duracao_seg(self) -> float:
        """Exemplo:
        >>> round(Palavra("oi", 1.0, 1.5).duracao_seg, 2)
        0.5
        """
        return round(self.fim_seg - self.inicio_seg, 3)


def normalizar_palavras(brutas: list[dict]) -> list[Palavra]:
    """Converte dicionários de qualquer fonte em `Palavra`, com fim garantido.

    Aceita `fim_seg`/`fim`/`end` quando a fonte informa; quando não informa (o
    caso do json3), o fim de cada palavra é o início da seguinte — assim o
    realce não deixa buraco entre uma palavra e outra.

    Exemplo:
        >>> palavras = normalizar_palavras(
        ...     [{"texto": "olá", "inicio_seg": 1.0}, {"texto": "mundo", "inicio_seg": 1.3}]
        ... )
        >>> [(p.texto, p.inicio_seg, p.fim_seg) for p in palavras]
        [('olá', 1.0, 1.3), ('mundo', 1.3, 1.7)]
    """
    limpas = [item for item in (_ler(bruta) for bruta in brutas) if item is not None]
    limpas.sort(key=lambda item: item[1])

    palavras: list[Palavra] = []
    for indice, (texto, inicio, fim) in enumerate(limpas):
        proximo_inicio = limpas[indice + 1][1] if indice + 1 < len(limpas) else None
        palavras.append(
            Palavra(
                texto=texto,
                inicio_seg=round(inicio, 3),
                fim_seg=round(_fim_de(inicio, fim, proximo_inicio), 3),
            )
        )
    return palavras


def _ler(bruta: dict) -> tuple[str, float, float | None] | None:
    """`(texto, inicio, fim|None)` ou `None` quando o item não é palavra."""
    if not isinstance(bruta, dict):
        return None
    texto = str(bruta.get("texto") or bruta.get("word") or "").strip()
    if not texto:
        return None
    inicio = _numero(bruta.get("inicio_seg", bruta.get("inicio", bruta.get("start"))))
    if inicio is None:
        return None
    return (
        texto,
        max(0.0, inicio),
        _numero(bruta.get("fim_seg", bruta.get("fim", bruta.get("end")))),
    )


def _fim_de(inicio: float, fim: float | None, proximo_inicio: float | None) -> float:
    if fim is not None and fim > inicio:
        return fim
    if proximo_inicio is not None and proximo_inicio > inicio:
        return proximo_inicio
    return inicio + _DURACAO_PADRAO_SEG


def _numero(valor: object) -> float | None:
    try:
        return float(valor)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def palavras_de_segmentos(segmentos: list[dict]) -> list[Palavra]:
    """Extrai as palavras de uma transcrição no formato do `json3_parser`.

    É o caminho de retaguarda: sem ASR local, a auto-legenda do YouTube já traz
    `palavras` com `inicio_seg` por palavra (D-337). A grafia é pior, mas o
    timing serve — e legenda com grafia imperfeita ainda é melhor que nenhuma.

    Exemplo:
        >>> segs = [{"palavras": [{"texto": "olá", "inicio_seg": 0.5}]}]
        >>> [p.texto for p in palavras_de_segmentos(segs)]
        ['olá']
    """
    brutas: list[dict] = []
    for segmento in segmentos:
        if not isinstance(segmento, dict):
            continue
        brutas.extend(p for p in segmento.get("palavras", []) or [] if isinstance(p, dict))
    return normalizar_palavras(brutas)


# Quanto cada parte do bruto pode sair mais longa que o planejado: o corte só termina
# em fim de quadro (até 42 ms a 24 fps), e o áudio em fim de pacote. Sobra maior que
# isto não é arredondamento, é registro de outro bruto.
_SOBRA_MAXIMA_POR_PARTE_SEG = 0.1


def alinhar_ao_bruto(
    palavras: list[Palavra],
    *,
    duracoes: list[float],
    duracao_real_seg: float,
    audio_offset_ms: int,
) -> list[Palavra]:
    """Leva os tempos PLANEJADOS da auto-legenda para onde a fala está no arquivo.

    A auto-legenda vem da live e foi remapeada somando a duração pedida de cada parte
    do bruto. O arquivo sai um pouco mais longo que a soma, porque cada parte termina
    em quadro inteiro; a diferença acumula e a legenda adianta (medido: 514 ms na
    última de 24 partes). A sobra é repartida por igual entre as partes, o que deixou
    no máximo 58 ms. O ajuste de áudio do corte move a voz inteira, e a palavra vai junto.

    Exemplo — três partes de 10 s que viraram um arquivo de 30,06 s:
        >>> palavras = [Palavra("a", 5.0, 5.4), Palavra("b", 25.0, 25.4)]
        >>> alinhadas = alinhar_ao_bruto(
        ...     palavras, duracoes=[10.0] * 3, duracao_real_seg=30.06, audio_offset_ms=0
        ... )
        >>> [p.inicio_seg for p in alinhadas]
        [5.0, 25.04]
    """
    por_parte = (duracao_real_seg - sum(duracoes)) / len(duracoes) if duracoes else 0.0
    if not 0 < por_parte <= _SOBRA_MAXIMA_POR_PARTE_SEG:
        por_parte = 0.0
    if not por_parte and not audio_offset_ms:
        return palavras

    comecos = list(accumulate(duracoes[:-1]))
    alinhadas: list[Palavra] = []
    for palavra in palavras:
        partes_antes = bisect_right(comecos, palavra.inicio_seg)
        desvio = partes_antes * por_parte + audio_offset_ms / 1000
        alinhadas.append(
            Palavra(
                texto=palavra.texto,
                inicio_seg=round(max(0.0, palavra.inicio_seg + desvio), 3),
                fim_seg=round(max(0.0, palavra.fim_seg + desvio), 3),
            )
        )
    return alinhadas


def recortar(palavras: list[Palavra], inicio_seg: float, fim_seg: float) -> list[Palavra]:
    """As palavras do intervalo, REBASEADAS para começar no zero do short.

    O short vira um arquivo próprio, cujo tempo zero é o `inicio_seg` do recorte.
    Manter o tempo do bruto aqui faria a legenda aparecer minutos depois do que
    devia — o mesmo tipo de erro que a `transcricao_final` já resolveu no corte.

    Exemplo:
        >>> palavras = [Palavra("a", 10.0, 10.4), Palavra("b", 11.0, 11.5)]
        >>> [(p.texto, p.inicio_seg) for p in recortar(palavras, 10.5, 12.0)]
        [('b', 0.5)]
    """
    return [
        Palavra(
            texto=p.texto,
            inicio_seg=round(max(0.0, p.inicio_seg - inicio_seg), 3),
            fim_seg=round(min(p.fim_seg, fim_seg) - inicio_seg, 3),
        )
        for p in palavras
        if p.inicio_seg >= inicio_seg and p.inicio_seg < fim_seg
    ]


def recortar_varios(
    palavras: list[Palavra], janelas: list[tuple[float, float, float]]
) -> list[Palavra]:
    """As palavras de VARIAS janelas, cada uma rebaseada no seu lugar (D-604).

    Um short pode ser uma colagem de pedacos descontinuos do bruto. Cada janela e
    `(inicio, fim, offset)`: onde ela comeca e acaba no bruto, e em que instante
    do SHORT ela entra. O offset e o que faz a fala do segundo pedaco aparecer
    depois do primeiro em vez de por cima dele.

    Recebe tuplas cruas, e nao `Segmento`, de proposito: cortar transcricao nao
    precisa saber o que e um segmento de short, e o acoplamento inverso faria
    este modulo — que o corte inteiro usa — depender do vocabulario dos shorts.

    A ORDEM e a das janelas, e nao a do relogio: o short pode abrir com o pedaco
    que vem depois na live. O resultado sai ordenado pelo tempo do SHORT, que e o
    unico que a legenda conhece.

    Exemplo — a fala dos 50s abre o short, e a dos 5s vem depois:
        >>> palavras = [Palavra("cinco", 5.0, 5.4), Palavra("cinquenta", 50.0, 50.6)]
        >>> janelas = [(45.0, 60.0, 0.0), (0.0, 30.0, 15.0)]
        >>> [(p.texto, p.inicio_seg) for p in recortar_varios(palavras, janelas)]
        [('cinquenta', 5.0), ('cinco', 20.0)]

    Uma janela so devolve exatamente o que `recortar` devolveria:
        >>> [(p.texto, p.inicio_seg) for p in recortar_varios(palavras, [(0.0, 30.0, 0.0)])]
        [('cinco', 5.0)]
    """
    recortadas: list[Palavra] = []
    for inicio, fim, offset in janelas:
        for palavra in recortar(palavras, inicio, fim):
            recortadas.append(
                Palavra(
                    texto=palavra.texto,
                    inicio_seg=round(palavra.inicio_seg + offset, 3),
                    fim_seg=round(palavra.fim_seg + offset, 3),
                )
            )
    return sorted(recortadas, key=lambda p: p.inicio_seg)
