"""As portas da conferência da legenda dos shorts (RN-58).

Endpoints (montados sob `/api/shorts`, pelo router dos shorts):
  GET  /conferencia-da-legenda        — a situação de cada short pronto e a fila
  POST /conferencia-da-legenda        — põe shorts na fila
  POST /conferencia-da-legenda/parar  — esvazia a fila
"""

from __future__ import annotations

from typing import Literal

from app.routers.resposta_api import RespostaApi
from app.services import conferencia_da_legenda
from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(prefix="/conferencia-da-legenda")


class ConferenciaDoShort(RespostaApi):
    short_id: str
    situacao: Literal[
        "nao_conferida",
        "na_fila",
        "conferindo",
        "sincronizada",
        "fora",
        "sem_medida",
        "desatualizada",
    ]
    # Só em `sem_medida`: por que não deu para medir.
    motivo: str
    # Positivo: a legenda aparece antes da voz.
    desvio_ms: int
    # Só em `fora`: constante | cresce | trecho.
    padrao: str
    comeca_em_seg: float
    palavras_casadas: int
    palavras_da_legenda: int
    fonte_da_legenda: str
    renderizar_resolve: bool


class ConferenciasResponse(RespostaApi):
    shorts: list[ConferenciaDoShort]
    conferindo: bool
    feitos: int
    total: int


class PedirConferenciaRequest(BaseModel):
    short_ids: list[str]


class ConferenciaPedidaResponse(RespostaApi):
    na_fila: int


class ConferenciaParadaResponse(RespostaApi):
    parada: bool


@router.get("", response_model=ConferenciasResponse)
async def listar_conferencias():
    return await conferencia_da_legenda.listar()


@router.post("", response_model=ConferenciaPedidaResponse)
async def pedir_conferencia(pedido: PedirConferenciaRequest):
    """Em segundo plano, um por vez. O resultado aparece no GET."""
    return {"na_fila": conferencia_da_legenda.pedir(pedido.short_ids)}


@router.post("/parar", response_model=ConferenciaParadaResponse)
async def parar_conferencia():
    conferencia_da_legenda.parar()
    return {"parada": True}
