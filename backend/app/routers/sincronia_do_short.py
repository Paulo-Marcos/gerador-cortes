"""Router: o ajuste de sincronia do short (RN-88), sob `/api/shorts/{short_id}/sincronia`."""

from typing import Literal

from app.routers.resposta_api import RespostaApi
from app.services import sincronia_do_short
from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter()


Modo = Literal["automatico", "manual", "como_esta"]


class SincroniaDoShortRequest(BaseModel):
    # Nulo = automático; zero = "como está"; outro valor = à mão.
    atraso_ms: int | None
    alvo: Literal["webcam", "imagem"] = "webcam"


class PedacoAtrasado(RespostaApi):
    """De quando a quando, no tempo do bruto, a webcam anda `atraso_ms`."""

    inicio_seg: float
    fim_seg: float
    atraso_ms: int


class CaixaDaWebcam(RespostaApi):
    """Onde a webcam fica no quadro do bruto, em frações dele."""

    x: float
    y: float
    w: float
    h: float


class QuantosMudam(RespostaApi):
    """Os outros shorts do corte que levar este ajuste mudaria."""

    mudam: int
    renderizados: int


class OutrosShorts(RespostaApi):
    mudados: int
    # Já tinham ajuste à mão, e ficaram com ele.
    mantidos: int


class AutomaticoDoShort(RespostaApi):
    """O que a medida da live manda fazer neste short, com o que se sabe agora."""

    situacao: Literal[
        "corrige",
        "no_tempo",
        "ja_no_bruto",
        "pouco",
        "ajustado_no_corte",
        "bruto_sem_registro",
        "sem_bruto",
        "sem_medida",
        "sem_live",
        "sem_sinal",
    ]
    # Em `corrige`, o maior ajuste; em `pouco`, o que se mediu e não se corrige.
    atraso_ms: int
    pedacos: list[PedacoAtrasado]


class ConferenciaDaSincronia(RespostaApi):
    """Se a imagem do vídeo andou o que se pediu. Não julga a boca."""

    situacao: Literal["aplicado", "fora", "nao_deu"]
    sobra_ms: int


class SincroniaDoVideo(RespostaApi):
    """Com que ajuste o vídeo pronto saiu."""

    modo: Modo
    alvo: Literal["webcam", "imagem"]
    # Só no automático: `falhou` = a live não pôde ser medida, e o vídeo saiu como o bruto.
    situacao: str
    atraso_ms: int
    conferencia: ConferenciaDaSincronia | None


class SincroniaDoShortResponse(RespostaApi):
    modo: Modo
    # Positivo: a boca aparece depois da voz, e a imagem é adiantada.
    atraso_ms: int | None
    alvo: Literal["webcam", "imagem"]
    maximo_ms: int
    automatico: AutomaticoDoShort
    caixa_da_webcam: CaixaDaWebcam
    outros: QuantosMudam
    # O bruto foi trocado depois do ajuste à mão: é preciso conferir de novo.
    bruto_mudou: bool
    video: SincroniaDoVideo | None
    # Renderizar de novo mudaria a sincronia do vídeo pronto.
    video_desatualizado: bool


@router.get("/{short_id}/sincronia", response_model=SincroniaDoShortResponse)
async def obter_sincronia(short_id: str) -> dict:
    return await sincronia_do_short.obter_ajuste(short_id)


@router.put("/{short_id}/sincronia", response_model=SincroniaDoShortResponse)
async def ajustar_sincronia(short_id: str, pedido: SincroniaDoShortRequest) -> dict:
    return await sincronia_do_short.ajustar(short_id, pedido.atraso_ms, pedido.alvo)


@router.post("/{short_id}/sincronia/levar", response_model=OutrosShorts)
async def levar_aos_outros(short_id: str):
    return await sincronia_do_short.levar_aos_outros(short_id)
