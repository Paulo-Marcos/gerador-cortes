"""Router: a filmstrip da linha do tempo do editor (D-1159, DIRECAO §7.3).

Endpoints:
  GET /{corte_id}/faixa-de-quadros — o plano da faixa (janela, passo, tamanho do
      quadro e a versão); extrai o sprite no primeiro pedido
  GET /{corte_id}/faixa-de-quadros/{versao}.jpg — o sprite, se a versão é a da janela atual

A versão está no endereço da imagem: o mesmo endereço nunca muda de conteúdo, e o
navegador pode guardá-la para sempre.
"""

from __future__ import annotations

from app.routers.resposta_api import RespostaApi
from app.services import faixa_de_quadros as servico
from fastapi import APIRouter
from fastapi.responses import FileResponse

router = APIRouter()

_CACHE_PARA_SEMPRE = "public, max-age=31536000, immutable"


class FaixaDeQuadrosResponse(RespostaApi):
    """O quadro `i` do sprite mostra o instante `offset_sec + i * passo_seg` da live."""

    corte_id: str
    versao: str
    offset_sec: float
    duracao_seg: float
    quantidade: int
    passo_seg: float
    largura_quadro: int
    altura_quadro: int


@router.get("/{corte_id}/faixa-de-quadros", response_model=FaixaDeQuadrosResponse)
async def obter_faixa_de_quadros(corte_id: str):
    return await servico.obter_faixa_de_quadros(corte_id)


@router.get("/{corte_id}/faixa-de-quadros/{versao}.jpg", response_class=FileResponse)
async def obter_imagem_da_faixa(corte_id: str, versao: str):
    sprite = await servico.caminho_da_imagem(corte_id, versao)
    return FileResponse(
        sprite, media_type="image/jpeg", headers={"Cache-Control": _CACHE_PARA_SEMPRE}
    )
