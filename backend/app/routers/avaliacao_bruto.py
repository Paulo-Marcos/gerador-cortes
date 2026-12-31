"""Router: avaliação automática do bruto (D-447).

Endpoints:
  GET  /tipos                     — vocabulário de apontamentos (rótulos da UI)
  GET  /corte/{corte_id}          — última avaliação (`null` = nunca avaliado)
  GET  /corte/{corte_id}/historico — a série completa daquele corte
  GET  /projeto/{projeto_id}      — a última avaliação de cada corte da live
  POST /corte/{corte_id}          — reavalia agora (o fluxo normal é automático)
  GET  /acerto                    — quanto a IA acerta nos motivos, por IA e por tipo
  POST /nota/{avaliacao_id}/abertura — o operador viu os motivos desta nota
  PUT  /nota/{avaliacao_id}/motivo/{indice} — a IA acertou neste motivo?

O disparo padrão é o fim da geração do bruto; o POST existe para reavaliar sem
regerar o vídeo — útil quando a skill do canal muda e você quer a nota nova.

Router próprio (e não `routers/cortes.py`, travado por quatro features sem
relação com isto), no mesmo padrão de `avaliacao_cortes`.
"""

from __future__ import annotations

from typing import Literal

from app.domain.compartilhado.provider_ia import ProviderIA
from app.domain.corte.acerto_da_nota import Julgamento, QuemJulgou
from app.domain.corte.avaliacao_bruto import GRAVIDADES, VEREDITOS, tipos_disponiveis
from app.domain.corte.motivos_no_bruto import MotivoSemTempo
from app.routers.resposta_api import RespostaApi
from app.services import acerto_da_nota
from app.services import avaliacao_bruto as avaliacao_store
from app.services.video_da_pos import FonteDaPos
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter()


class TipoApontamentoResponse(RespostaApi):
    slug: str
    rotulo: str


class ListaTiposApontamentoResponse(RespostaApi):
    tipos: list[TipoApontamentoResponse]


class ApontamentoResponse(RespostaApi):
    """Uma ressalva do avaliador. As chaves são as que o domínio reconstrói."""

    tipo: str
    rotulo: str
    gravidade: Literal[GRAVIDADES]
    momento: str
    descricao: str
    # RN-80: onde o player chega na live para ouvir o motivo. `None` = o motivo não tem
    # tempo, ou a nota é de antes de se guardarem os trechos avaliados.
    live_seg: float | None = None
    # RN-80: o ponto em si, na live e no vídeo que a Pós toca. Sem o segundo, o porquê. Só a
    # última nota do corte os traz.
    momento_na_live_seg: float | None = None
    momento_no_bruto_seg: float | None = None
    sem_momento_no_bruto: MotivoSemTempo | None = None
    # RN-92: a IA acertou? `julgado_por` separa o que o operador marcou do que o app deduziu;
    # os dois `None` = sem resposta. Só a última nota do corte os traz.
    julgamento: Julgamento | None = None
    julgado_por: QuemJulgou | None = None


class AvaliacaoBrutoResponse(RespostaApi):
    id: str
    corte_id: str
    projeto_id: str
    nota: int
    veredito: Literal[VEREDITOS]
    parecer: str
    apontamentos: list[ApontamentoResponse]
    duracao_seg: float
    duracao_hms: str
    total_emendas: int
    removido_seg: float
    modelo: str
    criado_em: str | None
    # D-1344: `False` = o bruto em disco é mais novo que esta nota, e a dele ainda vem. Só a
    # última nota do corte o diz.
    do_bruto_atual: bool | None = None
    # RN-80: em que vídeo da Pós os motivos tocam (`None` = em nenhum que se possa garantir), e
    # se ele tem os mesmos trechos que a nota avaliou.
    video_na_pos: FonteDaPos | None = None
    mesmos_trechos: bool | None = None
    # RN-92: o operador já abriu os motivos desta nota? Só a última nota do corte o diz.
    aberta: bool | None = None


class UltimaAvaliacaoBrutoResponse(RespostaApi):
    """`avaliacao` None = o corte nunca foi avaliado."""

    avaliacao: AvaliacaoBrutoResponse | None


class ListaAvaliacoesBrutoResponse(RespostaApi):
    avaliacoes: list[AvaliacaoBrutoResponse]


class AvaliacaoBrutoFeitaResponse(RespostaApi):
    avaliacao: AvaliacaoBrutoResponse


class JulgamentoDoMotivoRequest(BaseModel):
    """`None` desfaz a marca."""

    julgamento: Julgamento | None


class ContagemDeAcerto(RespostaApi):
    casos: int
    acertos: int
    # Quantos dos casos o operador marcou; os outros o app deduziu.
    marcados: int
    # `None` = casos de menos para uma porcentagem dizer alguma coisa.
    porcentagem: int | None


class AcertoPorTipo(ContagemDeAcerto):
    tipo: str
    rotulo: str


class AcertoDaIa(ContagemDeAcerto):
    ia: ProviderIA
    tipos: list[AcertoPorTipo]


class AcertoPorIaResponse(RespostaApi):
    ias: list[AcertoDaIa]


@router.get("/tipos", response_model=ListaTiposApontamentoResponse)
async def listar_tipos():
    return {"tipos": tipos_disponiveis()}


@router.get("/corte/{corte_id}", response_model=UltimaAvaliacaoBrutoResponse)
async def obter(corte_id: str):
    return {"avaliacao": await avaliacao_store.ultima_avaliacao(corte_id)}


@router.get("/corte/{corte_id}/historico", response_model=ListaAvaliacoesBrutoResponse)
async def listar_historico(corte_id: str):
    return {"avaliacoes": await avaliacao_store.historico(corte_id)}


@router.get("/projeto/{projeto_id}", response_model=ListaAvaliacoesBrutoResponse)
async def listar_do_projeto(projeto_id: str):
    return {"avaliacoes": await avaliacao_store.avaliacoes_do_projeto(projeto_id)}


@router.post("/corte/{corte_id}", response_model=AvaliacaoBrutoFeitaResponse)
async def avaliar_agora(corte_id: str, provider: ProviderIA | None = None):
    """Reavalia o bruto atual do corte, de forma síncrona (o caller espera)."""
    try:
        return {"avaliacao": await avaliacao_store.avaliar_bruto_via_claude(corte_id, provider)}
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/acerto", response_model=AcertoPorIaResponse)
async def acerto():
    return {"ias": await acerto_da_nota.acerto_por_ia()}


@router.post("/nota/{avaliacao_id}/abertura", response_model=UltimaAvaliacaoBrutoResponse)
async def abrir_motivos(avaliacao_id: str):
    corte_id = await acerto_da_nota.registrar_abertura(avaliacao_id)
    return {"avaliacao": await avaliacao_store.ultima_avaliacao(corte_id)}


@router.put("/nota/{avaliacao_id}/motivo/{indice}", response_model=UltimaAvaliacaoBrutoResponse)
async def julgar_motivo(avaliacao_id: str, indice: int, pedido: JulgamentoDoMotivoRequest):
    """A resposta é a última nota do corte, que pode já ser outra: a tela mostra essa."""
    corte_id = await acerto_da_nota.marcar_motivo(avaliacao_id, indice, pedido.julgamento)
    return {"avaliacao": await avaliacao_store.ultima_avaliacao(corte_id)}
