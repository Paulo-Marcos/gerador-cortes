"""Router: cada vídeo do canal frente ao normal da época dele (RN-68) e a curva de retenção (RN-70).

Router próprio porque o `projetos.py`, onde moram as outras rotas das Análises, já está
no teto de tamanho.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Literal

from app.domain.publicacao.frente_ao_canal import TipoDeVideo
from app.routers.resposta_api import RespostaApi
from app.services import curvas_de_retencao, frente_ao_canal
from fastapi import APIRouter, Query
from pydantic import ConfigDict

router = APIRouter()


class ComparacaoComOCanal(RespostaApi):
    """`diferenca` é em % nas views e em pontos na retenção."""

    model_config = ConfigDict(from_attributes=True)

    valor: float
    mediana: float | None
    diferenca: float | None
    base: int
    base_desde: date | None
    faltam: int


class VideoFrenteAoCanal(RespostaApi):
    video_id: str
    titulo: str
    duracao_seg: float
    publicado_em: date
    estado: Literal["medido", "falhou", "na_fila"]
    tenta_de_novo_em: date | None
    views: ComparacaoComOCanal | None
    retencao: ComparacaoComOCanal | None


class FrenteAoCanalResponse(RespostaApi):
    total: int
    medidos: int
    na_fila: int
    # No ar há menos de 28 dias: fora da lista e da conta.
    em_curso: int
    proximo_fecha_em: date | None
    # Quantos o app não publicou e tiveram o tipo decidido só pela duração.
    tipo_pela_duracao: int
    videos: list[VideoFrenteAoCanal]


class CurvaNormalDoCanal(RespostaApi):
    """`pontos` nulo = ainda sem base; `faltam` diz quantas curvas a completariam."""

    model_config = ConfigDict(from_attributes=True)

    pontos: list[float] | None
    base: int
    base_desde: date | None
    faltam: int


class AberturaDoVideo(RespostaApi):
    model_config = ConfigDict(from_attributes=True)

    segundo: int
    ficaram: float
    normal: float | None


class MarcaDaCurva(RespostaApi):
    """Um trecho do vídeo; `variacao` negativa = fração do público que saiu nele."""

    model_config = ConfigDict(from_attributes=True)

    inicio_seg: float
    fim_seg: float
    variacao: float


class LeituraDaCurva(RespostaApi):
    # 100 frações, uma por 1% do vídeo; passa de 1 onde houve volta.
    pontos: list[float]
    normal: CurvaNormalDoCanal
    abertura: AberturaDoVideo
    quedas: list[MarcaDaCurva]
    seguram: list[MarcaDaCurva]


class CurvaDeRetencaoResponse(RespostaApi):
    video_id: str
    titulo: str
    tipo: TipoDeVideo
    duracao_seg: float
    minimo_de_views: int
    estado: Literal["pronta", "na_fila", "falhou", "pouco_publico"]
    tenta_de_novo_em: datetime | None
    leitura: LeituraDaCurva | None


@router.get("", response_model=FrenteAoCanalResponse)
async def listar_frente_ao_canal(
    tipo: TipoDeVideo = TipoDeVideo.CORTE,
    pular: Annotated[int, Query(ge=0)] = 0,
    limite: Annotated[int, Query(ge=1, le=100)] = 30,
):
    """Views e retenção de cada vídeo em 28 dias e a mediana dos anteriores parecidos."""
    return await frente_ao_canal.listar(tipo, pular=pular, limite=limite)


@router.get("/{video_id}/curva", response_model=CurvaDeRetencaoResponse)
async def ler_curva_de_retencao(video_id: str):
    """Quanto do público seguia assistindo em cada ponto do vídeo, e o normal do canal."""
    return await curvas_de_retencao.ler(video_id)
