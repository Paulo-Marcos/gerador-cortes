"""Router: os temas e as passagens guardadas para eles (RN-60)."""

from app.routers.resposta_api import RespostaApi
from app.services import passagens
from fastapi import APIRouter, Response
from pydantic import BaseModel, ConfigDict

router = APIRouter()


class _DoServico(RespostaApi):
    model_config = ConfigDict(from_attributes=True)


class TemaResponse(_DoServico):
    id: str
    nome: str


class TemasResponse(_DoServico):
    temas: list[TemaResponse]


class PassagemResponse(_DoServico):
    id: str
    tema: str
    # Em segundos da live.
    inicio_seg: float
    fim_seg: float
    fala: str
    anotacao: str


class PassagensDoCorteResponse(_DoServico):
    passagens: list[PassagemResponse]


class GuardarPassagemRequest(BaseModel):
    # O nome: se o tema ainda não existe, nasce com ele.
    tema: str
    inicio_seg: float
    fim_seg: float
    anotacao: str = ""


class PassagemGuardadaResponse(_DoServico):
    passagem: PassagemResponse
    # O mesmo intervalo já estava neste tema: nada foi duplicado.
    ja_guardada: bool


@router.get("", response_model=TemasResponse)
async def listar_temas():
    return {"temas": await passagens.listar_temas()}


@router.get("/passagens-do-corte/{corte_id}", response_model=PassagensDoCorteResponse)
async def listar_passagens_do_corte(corte_id: str):
    """As passagens já guardadas que passam por este corte."""
    return {"passagens": await passagens.listar_do_corte(corte_id)}


@router.post("/passagens-do-corte/{corte_id}", response_model=PassagemGuardadaResponse)
async def guardar_passagem(corte_id: str, body: GuardarPassagemRequest):
    """Guarda um intervalo da live para um tema; repetido, não duplica."""
    return await passagens.guardar(
        corte_id,
        tema=body.tema,
        inicio_seg=body.inicio_seg,
        fim_seg=body.fim_seg,
        anotacao=body.anotacao,
    )


@router.delete("/passagens/{passagem_id}", status_code=204, response_class=Response)
async def desfazer_passagem(passagem_id: str):
    """Tira a passagem do tema."""
    await passagens.desfazer(passagem_id)
    return Response(status_code=204)
