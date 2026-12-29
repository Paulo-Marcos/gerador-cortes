"""A leitura do desempenho dos Reels na tela de Canais (RN-87)."""

from datetime import datetime

from app.services import desempenho_dos_reels
from app.services.desempenho_dos_reels import EstadoDaLeitura, Situacao
from app.services.tasks import fire_and_forget
from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter()


class DesempenhoDosReels(BaseModel):
    situacao: Situacao
    # Pronta para a tela; vazia quando não há o que dizer. Nunca traz o texto da Meta.
    mensagem: str
    lendo: bool
    ultima_leitura_em: datetime | None
    medidos: int
    aguardando: int
    sem_medida: int
    arquivo_do_token: str


def _resposta(estado: EstadoDaLeitura, *, lendo: bool = False) -> DesempenhoDosReels:
    return DesempenhoDosReels(**{**vars(estado), "lendo": lendo or estado.lendo})


@router.get("", response_model=DesempenhoDosReels)
async def ver_desempenho_dos_reels():
    return _resposta(await desempenho_dos_reels.estado())


@router.post("/ler", response_model=DesempenhoDosReels, status_code=202)
async def ler_desempenho_dos_reels():
    """Lê agora, em fundo: com muitos Reels passa de um minuto, e a tela acompanha pelo GET."""
    estado = await desempenho_dos_reels.estado()
    if not estado.lendo:
        fire_and_forget(desempenho_dos_reels.ler_reels(), name="reels-agora")
    return _resposta(estado, lendo=True)
