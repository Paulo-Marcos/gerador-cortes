"""Router: os temas e as passagens guardadas para eles (RN-60, RN-63)."""

from app.routers.resposta_api import RespostaApi
from app.services import passagens
from app.services.projeto import ProjetoService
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


class PassagemComOrigemResponse(PassagemResponse):
    # O título só vem quando se sabe: ver `response_model_exclude_none` na rota.
    model_config = ConfigDict(json_schema_serialization_defaults_required=False)

    tema_id: str
    url_da_live: str
    # Vazia quando a live foi baixada sem a data.
    data_da_live: str
    # Não vem na passagem antiga cuja live já tinha saído do app.
    titulo_da_live: str | None = None


class PassagensGuardadasResponse(_DoServico):
    passagens: list[PassagemComOrigemResponse]
    # Os vídeos que ficaram das lives já limpas.
    espaco_dos_videos_mb: float


class PrevisaoDasPassagensResponse(_DoServico):
    com_video: int
    # O vídeo da live já não está no disco: delas ficam a fala e o link.
    sem_video: int
    # Estimado para o que ainda não foi copiado.
    espaco_mb: float


class AnotarPassagemRequest(BaseModel):
    # Vazia apaga a anotação que havia.
    anotacao: str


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


@router.get(
    "/passagens",
    response_model=PassagensGuardadasResponse,
    response_model_exclude_none=True,
)
async def listar_passagens_guardadas():
    """As passagens de todos os temas, a guardada por último primeiro."""
    return {
        "passagens": await passagens.listar_guardadas(),
        "espaco_dos_videos_mb": await passagens.espaco_dos_videos_mb(),
    }


@router.get("/passagens-da-live/{projeto_id}", response_model=PrevisaoDasPassagensResponse)
async def prever_passagens_da_live(projeto_id: str):
    """O que fica guardado para temas se esta live for removida do app."""
    return await ProjetoService.prever_passagens(projeto_id)


@router.put("/passagens/{passagem_id}/anotacao", status_code=204, response_class=Response)
async def anotar_passagem(passagem_id: str, body: AnotarPassagemRequest):
    """Troca a anotação da passagem."""
    await passagens.anotar(passagem_id, body.anotacao)
    return Response(status_code=204)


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
