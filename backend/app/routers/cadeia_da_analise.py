"""Router: a cadeia da análise da live (RN-61): acompanhar, pedir e repetir.

A cadeia parte sozinha no fim da transcrição; estas rotas são o que a tela tem para
mostrar em que passo ela está e para o operador pedir de novo.
"""

from dataclasses import asdict
from typing import Literal

from app.domain.compartilhado.provider_ia import ProviderIA
from app.domain.projeto.cadeia_da_analise import IAS_DA_CADEIA, NOME_DA_IA, Situacao
from app.routers.resposta_api import (
    MensagemResponse,
    RespostaApi,
    RespostaComCamposOpcionais,
)
from app.services import cadeia_da_analise
from fastapi import APIRouter

router = APIRouter()


class EtapaDaCadeiaResponse(RespostaApi):
    etapa: ProviderIA | Literal["trechos"]
    situacao: Situacao
    # Por que falhou; vazio nas outras situações.
    motivo: str


class MapaDaCadeiaResponse(RespostaApi):
    situacao: Situacao
    motivo: str


class SituacaoDaCadeiaResponse(RespostaComCamposOpcionais):
    em_curso: bool
    # Na fila atrás de outra live: uma é analisada por vez.
    aguardando_a_vez: bool
    # Vazia na live que nunca pediu a cadeia (as de antes da RN-61).
    etapas: list[EtapaDaCadeiaResponse]
    trechos_feitos: int
    trechos_total: int
    pode_repetir: bool
    # RN-75: o mapa de assuntos, enquanto a live nova o espera ou depois de ele falhar.
    assuntos: MapaDaCadeiaResponse | None = None


@router.get(
    "/{projeto_id}/cadeia",
    response_model=SituacaoDaCadeiaResponse,
    response_model_exclude_none=True,
)
async def situacao_da_cadeia(projeto_id: str):
    """Em que passo a análise automática da live está, e o que falhou."""
    return asdict(await cadeia_da_analise.situacao(projeto_id))


@router.post("/{projeto_id}/cadeia", response_model=MensagemResponse, status_code=202)
async def pedir_cadeia(projeto_id: str, usar_diarizacao: bool = True, as_duas: bool = False):
    """Analisa a live e gera os trechos, em segundo plano. Aditiva (D-298).

    Com as IAs que o canal escolheu para a análise (RN-89); `as_duas` é o botão que pede as
    duas nesta live, seja qual for a escolha.
    """
    ias = await cadeia_da_analise.pedir(
        projeto_id,
        usar_diarizacao=usar_diarizacao,
        ias=IAS_DA_CADEIA if as_duas else None,
    )
    quais = " e ".join(f"o {NOME_DA_IA[ia]}" for ia in ias)
    return {"message": f"Comecei a análise com {quais}. Pode fechar a tela."}


@router.post("/{projeto_id}/cadeia/repetir", response_model=MensagemResponse, status_code=202)
async def repetir_cadeia(projeto_id: str):
    """Roda de novo só o que faltou: a IA que já respondeu não é chamada."""
    await cadeia_da_analise.repetir(projeto_id)
    return {"message": "Repetindo o que faltou da análise."}
