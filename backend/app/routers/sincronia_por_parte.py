"""Router: a sincronia por parte do corte (RN-64).

As partes ajustadas à mão viajam no próprio corte (`PATCH /cortes/{id}`); aqui a tela lê
o que a medida automática achou.
"""

from typing import Literal

from app.routers.resposta_api import RespostaApi
from app.services import sincronia_por_parte
from fastapi import APIRouter

router = APIRouter()


class IntervaloDaLive(RespostaApi):
    inicio_seg: float
    fim_seg: float


class ParteAutomatica(IntervaloDaLive):
    """Um degrau da medida dentro do corte, e os trechos do bruto que ele corrige."""

    camada: Literal["webcam", "tela"]
    atraso_ms: int
    trechos: list[IntervaloDaLive]
    no_bruto: bool


class RetanguloDaCamada(RespostaApi):
    """Posição no quadro, em frações de 0 a 1."""

    x: float
    y: float
    w: float
    h: float


class CaixasDasCamadas(RespostaApi):
    webcam: RetanguloDaCamada
    tela: RetanguloDaCamada


class SincroniaDoCorteResponse(RespostaApi):
    medida: Literal["sem_medida", "sem_sinal", "medida"]
    caixas: CaixasDasCamadas
    automaticas: list[ParteAutomatica]


@router.get("/{corte_id}", response_model=SincroniaDoCorteResponse)
async def obter_sincronia(corte_id: str):
    return await sincronia_por_parte.obter_sincronia_do_corte(corte_id)
