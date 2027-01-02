"""Router: o vídeo resumo de uma live (RN-93)."""

from app.domain.passagem.resumo_da_live import MAIOR_DURACAO_MIN, MENOR_DURACAO_MIN
from app.routers.resposta_api import MensagemResponse, RespostaApi
from app.services import pedido_do_resumo
from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter()


class ResumoProntoResponse(RespostaApi):
    # O tema em que o roteiro mora: é por ele que se abre a montagem.
    tema_id: str
    tema: str
    passagens: int


class ResumoDaLiveResponse(RespostaApi):
    gerando: bool
    # Por que a última tentativa falhou; vazio se não falhou.
    falha: str
    # Por que hoje não dá para pedir, com a saída; vazio se dá.
    impedimento: str
    # O mais novo primeiro.
    resumos: list[ResumoProntoResponse]
    # Em minutos: a última que o canal pediu, ou a de fábrica, e até onde dá para ir.
    duracao_min: int
    duracao_max: int
    menor_duracao: int
    maior_duracao: int


class PedidoDeResumo(BaseModel):
    duracao_min: int
    duracao_max: int


@router.get("/{projeto_id}/resumo-da-live", response_model=ResumoDaLiveResponse)
async def ler_resumo_da_live(projeto_id: str):
    """Os resumos desta live, e se um novo está sendo montado, falhou ou não pode ser pedido."""
    lido = await pedido_do_resumo.ler(projeto_id)
    return ResumoDaLiveResponse(
        gerando=lido.gerando,
        falha=lido.falha,
        impedimento=lido.impedimento,
        resumos=[ResumoProntoResponse(**vars(r)) for r in lido.resumos],
        duracao_min=lido.duracao.min_min,
        duracao_max=lido.duracao.max_min,
        menor_duracao=MENOR_DURACAO_MIN,
        maior_duracao=MAIOR_DURACAO_MIN,
    )


@router.post("/{projeto_id}/resumo-da-live", response_model=MensagemResponse, status_code=202)
async def montar_resumo_da_live(projeto_id: str, body: PedidoDeResumo):
    """Monta um roteiro novo, em segundo plano. Os que existem ficam como estão."""
    await pedido_do_resumo.pedir(projeto_id, min_min=body.duracao_min, max_min=body.duracao_max)
    return {"message": "Montando o resumo da live."}
