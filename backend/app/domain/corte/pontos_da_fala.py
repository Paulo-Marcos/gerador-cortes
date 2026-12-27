"""Os pontos numerados da fala do corte, em que a IA diz onde cada capítulo começa (RN-74).

A IA erra o horário que escreve: soma, arredonda e passa do fim do vídeo. Aqui ela só escolhe
o número de um ponto que existe, e o segundo é o da fala.

Módulo puro.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Any

from app.domain.corte.capitulos import tempo_do_capitulo

# Um ponto fecha no fim da frase ou numa pausa, passado o mínimo; sem isso, na fala seguinte
# ao máximo. Mais curto incha o pedido sem ganhar lugar onde um assunto comece.
_PONTO_MIN_SEG = 5.0
_PONTO_MAX_SEG = 10.0
_PAUSA_SEG = 0.6
_FIM_DE_FRASE = (".", "?", "!", "…")


@dataclass(frozen=True)
class Ponto:
    numero: int
    inicio_seg: float
    texto: str

    @property
    def linha(self) -> str:
        """O ponto como a IA o lê."""
        return f"[{self.numero}] ({tempo_do_capitulo(self.inicio_seg)}) {self.texto}"


@dataclass(frozen=True)
class _Pedaco:
    inicio: float
    texto: str
    abre_fala: bool
    depois_de_pausa: bool


def pontos_da_fala(segmentos: Any) -> list[Ponto]:
    """A transcrição do corte (`start`, `texto` e, quando há, `palavras`) em pontos.

    Exemplo:
        >>> fala = [{"start": 0, "end": 6, "texto": "Um."}, {"start": 6, "end": 9, "texto": "Dois"}]
        >>> [(p.numero, p.inicio_seg) for p in pontos_da_fala(fala)]
        [(1, 0.0), (2, 6.0)]
    """
    grupos: list[list[_Pedaco]] = []
    for pedaco in _pedacos(segmentos if isinstance(segmentos, list) else []):
        if not grupos or _comeca_outro(grupos[-1], pedaco):
            grupos.append([])
        grupos[-1].append(pedaco)
    return [
        Ponto(numero, grupo[0].inicio, " ".join(p.texto for p in grupo))
        for numero, grupo in enumerate(grupos, 1)
    ]


def _comeca_outro(grupo: Sequence[_Pedaco], pedaco: _Pedaco) -> bool:
    dura = pedaco.inicio - grupo[0].inicio
    if dura >= _PONTO_MIN_SEG and (
        pedaco.depois_de_pausa or grupo[-1].texto.endswith(_FIM_DE_FRASE)
    ):
        return True
    return dura >= _PONTO_MAX_SEG and pedaco.abre_fala


def _pedacos(segmentos: list) -> Iterator[_Pedaco]:
    """Palavra a palavra quando a fala traz o tempo delas: a frase pode começar no meio."""
    fim_da_anterior: float | None = None
    for segmento in segmentos:
        if not isinstance(segmento, dict):
            continue
        texto, inicio = _texto(segmento), _numero(segmento.get("start"))
        if not texto or inicio is None:
            continue
        pausa = fim_da_anterior is not None and inicio - fim_da_anterior >= _PAUSA_SEG
        for i, (comeca, palavra) in enumerate(_palavras(segmento) or [(inicio, texto)]):
            yield _Pedaco(comeca, palavra, abre_fala=i == 0, depois_de_pausa=pausa and i == 0)
        fim_da_anterior = _numero(segmento.get("end"))


def _palavras(segmento: dict) -> list[tuple[float, str]]:
    palavras = segmento.get("palavras")
    if not isinstance(palavras, list):
        return []
    lidas = [(_numero(p.get("inicio_seg")), _texto(p)) for p in palavras if isinstance(p, dict)]
    com_tempo = [(inicio, texto) for inicio, texto in lidas if inicio is not None and texto]
    # Faltando o tempo de alguma, a fala inteira é que vale: nenhuma palavra pode sumir.
    return com_tempo if len(com_tempo) == len(palavras) else []


def _texto(item: dict) -> str:
    return " ".join(str(item.get("texto") or "").split())


def _numero(valor: object) -> float | None:
    try:
        return float(valor)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def versao_da_fala(pontos: Sequence[Ponto]) -> str:
    """Muda se a fala mudar: o número de um ponto só vale na transcrição em que foi lido."""
    lido = "|".join(f"{p.inicio_seg:.3f} {p.texto}" for p in pontos)
    return hashlib.sha256(lido.encode()).hexdigest()[:8]


def pedido_dos_capitulos(pontos: Sequence[Ponto]) -> str:
    """O formato de `chapters`, no fim do pedido: vale com a skill que o canal já tem.

    Vazio quando não há fala com tempo.
    """
    if not pontos:
        return ""
    return (
        "\n\n=== CAPÍTULOS: COMO INDICAR ONDE COMEÇAM ===\n"
        "A transcrição vem em pontos numerados: [número] (tempo) fala. Neste pedido, cada item "
        "de `chapters` diz o NÚMERO DO PONTO em que o assunto começa. O programa calcula o tempo "
        "a partir dele, então não escreva horário:\n"
        '"chapters": [{"ponto": 1, "titulo": ""}, {"ponto": 14, "titulo": ""}]\n'
        "- Escolha o ponto em que a fala sobre o assunto começa, e não o anterior nem o do meio.\n"
        f"- Os pontos vão de {pontos[0].numero} a {pontos[-1].numero}; o primeiro capítulo é o "
        f"ponto {pontos[0].numero}, e os números sobem.\n"
        "- Cada capítulo dura ao menos 10 segundos, o último também. No mínimo 3, ou `[]` se o "
        "corte não tiver etapas claras."
    )
