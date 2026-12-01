"""Router: pausar e retomar a fila de render (D-1145, DIRECAO §7.11)."""

from __future__ import annotations

from app.routers.resposta_api import RespostaApi
from app.services.render import pausa_da_fila
from fastapi import APIRouter

router = APIRouter()


class PausaDaFilaResponse(RespostaApi):
    pausada: bool


@router.get("/pausa", response_model=PausaDaFilaResponse)
async def consultar_pausa():
    return {"pausada": pausa_da_fila.fila_pausada()}


@router.post("/pausar", response_model=PausaDaFilaResponse)
async def pausar():
    """O render em curso termina; nenhum render novo começa até o "Retomar"."""
    return {"pausada": pausa_da_fila.pausar_fila()}


@router.post("/retomar", response_model=PausaDaFilaResponse)
async def retomar():
    return {"pausada": pausa_da_fila.retomar_fila()}
