"""Onde a janela da câmera para quando o short acompanha o rosto (RN-62).

No palco, a câmera costuma ser mais larga que a janela em que ela cai, e o excesso
sai dos dois lados por igual. Isso centra a CÂMERA, e não a pessoa: quem senta à
esquerda aparece à esquerda, ou cortado. Aqui a janela se centra no rosto.

## O que limita a janela

A janela anda dentro do recorte e nunca passa dele: fora dali é a moldura da live.
Se o próprio recorte trouxer um pedaço da faixa verde numa das laterais, a janela
também para antes dela. Centralizada, ela podia nem mostrar aquela faixa, e andar até
o rosto não pode trazê-la de volta.

## Um ponto só

A janela fica parada o trecho inteiro. Quem anda no quadro não arrasta a câmera.

A prévia e o render leem o mesmo `Recorte`, então a conta feita aqui vale para os dois.

Sem I/O.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from math import ceil, floor

from app.domain.short.palco_short import Ajuste, PlanoPalco, Recorte

# A região que mostra quem fala. A `tela` fica de fora mesmo em tela cheia: o rosto
# que aparecer nela é o de um vídeo assistido, e não o do apresentador.
_REGIOES_DA_CAMERA = ("pessoa", "quadro")

# Distância até o centro, em fração da largura da janela, a partir da qual o operador
# nota que o rosto não ficou no meio. Abaixo dela, parar no limite não é notícia.
_FORA_DO_CENTRO = 0.05

# A janela anda de dois em dois pixels: o ffmpeg arredonda sozinho o crop ímpar em
# yuv420p, e a prévia não.
_PASSO = 2


class EstadoDoRosto(str, Enum):
    """O que o "acompanhar o rosto" fez neste trecho.

    NO_ROSTO     — a janela se centrou no rosto.
    NO_LIMITE    — centrar passaria da câmera ou traria a faixa: parou antes.
    NO_CENTRO    — ligado, mas sem rosto certo: vale o centro de sempre.
    DESLIGADO    — o operador não quer, ou o short é de antes da regra.
    INDISPONIVEL — neste arranjo a janela não tem para onde andar.
    """

    NO_ROSTO = "no_rosto"
    NO_LIMITE = "no_limite"
    NO_CENTRO = "no_centro"
    DESLIGADO = "desligado"
    INDISPONIVEL = "indisponivel"


@dataclass(frozen=True)
class LeituraDaCamera:
    """O que se viu dentro do recorte da câmera, em frações da largura dele."""

    centro_x: float | None
    motivo: str
    livre: tuple[float, float] = (0.0, 1.0)
    """De onde até onde não há faixa da live nas laterais."""


@dataclass(frozen=True)
class RostoNoPalco:
    """O estado e a frase que a tela mostra."""

    estado: EstadoDoRosto
    motivo: str


def achar_camera(plano: PlanoPalco) -> int | None:
    """O índice do recorte que mostra quem fala, ou `None`."""
    for indice, recorte in enumerate(plano.recortes):
        if recorte.regiao in _REGIOES_DA_CAMERA and recorte.slot.ajuste == Ajuste.COBRIR:
            return indice
    return None


def explicar_impedimento(plano: PlanoPalco) -> str:
    """Por que a janela não tem para onde andar. Vazio quando tem."""
    indice = achar_camera(plano)
    if indice is None:
        return "Este arranjo não mostra a câmera, então não há rosto para acompanhar."
    recorte = plano.recortes[indice]
    if recorte.escala[0] - recorte.slot.w < _PASSO:
        return "O recorte da câmera já cabe inteiro na largura da janela: não há para onde andar."
    return ""


def posicionar(plano: PlanoPalco, leitura: LeituraDaCamera) -> tuple[PlanoPalco, RostoNoPalco]:
    """O plano com a janela da câmera no rosto, e o que dizer sobre isso.

    Exemplo (câmera 1840x814 numa janela quadrada, rosto a 30% da largura):
        >>> from app.domain.short.arranjo_short import de_chave, montar_modelo
        >>> from app.domain.short.palco_short import montar_plano
        >>> regioes = {"pessoa": {"x": 40, "y": 140, "w": 1840, "h": 814}}
        >>> plano = montar_plano(montar_modelo(de_chave("pessoa_em_janela"), regioes), regioes)
        >>> plano.recortes[0].desloca
        (681, 0)
        >>> novo, rosto = posicionar(plano, LeituraDaCamera(0.3, "rosto em 12 de 12 quadros"))
        >>> novo.recortes[0].desloca, rosto.estado.value
        ((192, 0), 'no_rosto')
    """
    indice = achar_camera(plano)
    if indice is None or leitura.centro_x is None:
        return plano, _no_centro(leitura.motivo)

    recorte = plano.recortes[indice]
    inicio = _calcular_inicio(recorte, leitura.centro_x, leitura.livre)
    if inicio is None:
        return plano, _no_centro("a faixa da live não deixa espaço para a janela andar")

    recortes = list(plano.recortes)
    recortes[indice] = replace(recorte, inicio_x=inicio)
    novo = replace(plano, recortes=recortes)

    sobra = abs(leitura.centro_x * recorte.escala[0] - (inicio + recorte.slot.w / 2))
    if sobra > recorte.slot.w * _FORA_DO_CENTRO:
        return novo, RostoNoPalco(
            EstadoDoRosto.NO_LIMITE,
            "O rosto está perto da borda da câmera: a janela parou no limite, sem sair dela.",
        )
    return novo, RostoNoPalco(
        EstadoDoRosto.NO_ROSTO, f"A janela está centrada no rosto ({leitura.motivo})."
    )


def _no_centro(motivo: str) -> RostoNoPalco:
    return RostoNoPalco(EstadoDoRosto.NO_CENTRO, f"A janela ficou no centro da câmera: {motivo}.")


def _calcular_inicio(recorte: Recorte, centro_x: float, livre: tuple[float, float]) -> int | None:
    """O começo da janela no conteúdo escalado, ou `None` se ela não cabe na parte livre."""
    largura = recorte.escala[0]
    primeiro = ceil(livre[0] * largura / _PASSO) * _PASSO
    ultimo = floor((livre[1] * largura - recorte.slot.w) / _PASSO) * _PASSO
    if primeiro > ultimo:
        return None
    desejado = round((centro_x * largura - recorte.slot.w / 2) / _PASSO) * _PASSO
    return max(primeiro, min(desejado, ultimo))
