"""Router: a suspensão da fila de IA e o "Retomar" (#578, RN-52)."""

from __future__ import annotations

from datetime import datetime

from app.domain.compartilhado.provider_ia import ProviderIA
from app.routers.resposta_api import RespostaApi
from app.services import suspensao_da_ia
from app.services.canal import troca_de_ia
from fastapi import APIRouter

router = APIRouter()


class SuspensaoResponse(RespostaApi):
    provider: ProviderIA
    nome: str
    falhas: int
    causa: str
    mensagem: str
    etapa: str
    desde: datetime


class SuspensoesResponse(RespostaApi):
    suspensoes: list[SuspensaoResponse]


class TrocasResponse(RespostaApi):
    avisos: list[str]


@router.get("/trocas", response_model=TrocasResponse)
async def listar_trocas():
    """RN-90: o que a outra IA fez no lugar da escolhida, desde o último "Entendi"."""
    return {"avisos": troca_de_ia.avisos()}


@router.delete("/trocas", response_model=TrocasResponse)
async def dispensar_trocas():
    troca_de_ia.dispensar_avisos()
    return {"avisos": troca_de_ia.avisos()}


@router.get("/suspensoes", response_model=SuspensoesResponse)
async def listar_suspensoes():
    return {"suspensoes": suspensao_da_ia.listar_suspensoes()}


@router.post("/{provider}/retomar", response_model=SuspensoesResponse)
async def retomar(provider: ProviderIA):
    """Os lotes parados continuam; se a próxima chamada falhar, suspende de novo."""
    return {"suspensoes": suspensao_da_ia.retomar_ia(provider)}
