"""O ritmo de leitura das cenas do canal ativo, na tela de Canais (D-1338)."""

from app.domain.corte.tempo_de_leitura import (
    RITMO_MAXIMO,
    RITMO_MINIMO,
    RITMO_PADRAO,
    SEGUNDOS_PARA_ACHAR_O_CARD,
    TEMPO_MAXIMO_MAIOR_SEG,
    TEMPO_MAXIMO_MENOR_SEG,
    RitmoDeLeitura,
)
from app.routers.resposta_api import RespostaApi
from app.services.canal import ritmo_das_cenas
from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter()


class RitmoDasCenasRequest(BaseModel):
    palavras_por_minuto: int
    tempo_maximo_seg: int


class RitmoDasCenas(RespostaApi):
    """O ritmo do canal, com o padrão e os limites que a tela mostra."""

    palavras_por_minuto: int
    tempo_maximo_seg: int
    padrao_palavras_por_minuto: int = RITMO_PADRAO.palavras_por_minuto
    padrao_tempo_maximo_seg: int = RITMO_PADRAO.tempo_maximo_seg
    ritmo_minimo: int = RITMO_MINIMO
    ritmo_maximo: int = RITMO_MAXIMO
    tempo_maximo_menor_seg: int = TEMPO_MAXIMO_MENOR_SEG
    tempo_maximo_maior_seg: int = TEMPO_MAXIMO_MAIOR_SEG
    segundos_para_achar: float = SEGUNDOS_PARA_ACHAR_O_CARD


def _resposta(ritmo: RitmoDeLeitura) -> RitmoDasCenas:
    return RitmoDasCenas(
        palavras_por_minuto=ritmo.palavras_por_minuto, tempo_maximo_seg=ritmo.tempo_maximo_seg
    )


@router.get("/ativo/ritmo-das-cenas", response_model=RitmoDasCenas)
def obter_ritmo_das_cenas():
    return _resposta(ritmo_das_cenas.ritmo_do_canal())


@router.put("/ativo/ritmo-das-cenas", response_model=RitmoDasCenas)
def gravar_ritmo_das_cenas(body: RitmoDasCenasRequest):
    """Grava o ritmo; fora dos limites é recusado com 400."""
    return _resposta(ritmo_das_cenas.gravar_ritmo(body.palavras_por_minuto, body.tempo_maximo_seg))
