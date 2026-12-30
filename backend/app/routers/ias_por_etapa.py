"""A tela "Qual IA faz cada etapa", por canal (RN-89). Montada pelo router das skills."""

from __future__ import annotations

from app.domain.compartilhado.provider_ia import ProviderIA
from app.services.canal import ia_por_etapa
from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter()


class IaDaEtapaResponse(BaseModel):
    key: str
    grupo: str
    rotulo: str
    descricao: str
    valor: str
    padrao: str
    opcoes: list[str]
    # Quem atende o clique sem escolha: a que os botões da etapa destacam.
    ia_do_clique: ProviderIA


class ListaIasPorEtapaResponse(BaseModel):
    etapas: list[IaDaEtapaResponse]
    # RN-90: com a IA da etapa fora, a outra faz o que roda sozinho.
    troca_sozinha: bool


class UpdateIasPorEtapaRequest(BaseModel):
    """Etapa → IA; só as informadas mudam. Vazio volta ao padrão de fábrica."""

    escolhas: dict[str, str] = {}
    troca_sozinha: bool | None = None


def _para_response_ias(escolhas: list[ia_por_etapa.EscolhaDescrita]) -> ListaIasPorEtapaResponse:
    return ListaIasPorEtapaResponse(
        troca_sozinha=ia_por_etapa.ler().troca_sozinha,
        etapas=[
            IaDaEtapaResponse(
                key=e.na_tela.etapa,
                grupo=e.na_tela.grupo,
                rotulo=e.na_tela.rotulo,
                descricao=e.na_tela.descricao,
                valor=e.valor,
                padrao=e.padrao,
                opcoes=list(e.opcoes),
                ia_do_clique=e.ia_do_clique,
            )
            for e in escolhas
        ],
    )


@router.get("/ias-por-etapa", response_model=ListaIasPorEtapaResponse)
async def listar_ias_por_etapa():
    return _para_response_ias(ia_por_etapa.descrever())


@router.put("/ias-por-etapa", response_model=ListaIasPorEtapaResponse)
async def editar_ias_por_etapa(body: UpdateIasPorEtapaRequest):
    if body.troca_sozinha is not None:
        ia_por_etapa.definir_a_troca(body.troca_sozinha)
    return _para_response_ias(ia_por_etapa.definir(body.escolhas))
