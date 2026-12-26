"""Router: o mapa de assuntos da live (RN-75)."""

from app.models import AssuntoDaLive
from app.routers.resposta_api import MensagemResponse, RespostaApi
from app.services import pedido_dos_assuntos
from app.services.assuntos_da_live import ORIGEM_SEM_FALA
from app.services.pedido_dos_assuntos import SituacaoDoMapa
from fastapi import APIRouter

router = APIRouter()


class AssuntoResponse(RespostaApi):
    id: str
    # Em segundos da live.
    inicio_seg: float
    fim_seg: float
    titulo: str
    resumo: str
    # Um nome, que pode ainda não ser um tema do canal. Vazio: a IA não sugeriu.
    tema_sugerido: str
    # Intervalo em que ninguém fala, achado pela transcrição, e não pela IA.
    sem_fala: bool


class MapaDeAssuntosResponse(RespostaApi):
    situacao: SituacaoDoMapa
    # Por que falhou; vazio nas outras situações.
    motivo: str
    assuntos: list[AssuntoResponse]


@router.get("/{projeto_id}/assuntos", response_model=MapaDeAssuntosResponse)
async def ler_assuntos(projeto_id: str):
    """Os assuntos da live, em ordem, ou por que ainda não há mapa."""
    mapa = await pedido_dos_assuntos.ler(projeto_id)
    return MapaDeAssuntosResponse(
        situacao=mapa.situacao,
        motivo=mapa.motivo,
        assuntos=[_para_a_tela(a) for a in mapa.assuntos],
    )


@router.post("/{projeto_id}/assuntos", response_model=MensagemResponse, status_code=202)
async def gerar_assuntos(projeto_id: str):
    """Gera o mapa da live que não o tem, em segundo plano. O que existe não é refeito."""
    await pedido_dos_assuntos.pedir(projeto_id)
    return {"message": "Separando os assuntos da live."}


def _para_a_tela(assunto: AssuntoDaLive) -> AssuntoResponse:
    return AssuntoResponse(
        id=assunto.id,
        inicio_seg=assunto.inicio_seg,
        fim_seg=assunto.fim_seg,
        titulo=assunto.titulo,
        resumo=assunto.resumo,
        tema_sugerido=assunto.tema_sugerido,
        sem_fala=assunto.origem == ORIGEM_SEM_FALA,
    )
