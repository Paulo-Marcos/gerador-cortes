"""Router: a referência do público e os blocos de publicação, por canal (D-908).

Montado sob `/api/editorial-skills/escalonamento`, ao lado dos pesos do
ranking (D-351): é a mesma tela de Canais que edita os dois, e registrar um
router novo exigiria tocar `main.py`, travado.

  GET  /                       — o do canal, o padrão e se há diferença
  PUT  /publico                — grava as faixas do público
  PUT  /destinos/{destino}     — grava os blocos de um destino
  PUT  /destinos/{destino}/fila — grava o controle da fila de um destino (RN-84)
  GET  /destinos/{destino}/sugestao — blocos espalhados pela janela forte
  GET  /sugestoes              — os horários sugeridos por rede e a origem (RN-86)
  POST /reset/{chave}          — volta `publico`, um destino ou `fila:<destino>` ao padrão

O router só traduz: a validação mora no domínio e sobe como `ErroDeDominio`
(`EscalonamentoInvalido` → 400 pelo tratador global).
"""

from __future__ import annotations

from datetime import date

from app.domain.publicacao.desempenho_por_horario import Situacao
from app.domain.publicacao.sugestao_de_horarios import Origem
from app.services import sugestao_de_horarios
from app.services.canal import escalonamento_settings
from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

router = APIRouter()


class FaixaDoPublicoModel(BaseModel):
    """Uma faixa de horas de um dia da semana (0 = segunda) e a força do público."""

    dia: int
    inicio: int
    fim: int
    intensidade: str


class ParametrosDoDestinoModel(BaseModel):
    """Como um destino distribui os itens ao longo do dia."""

    blocos: list[str]
    itens_por_bloco: int
    teto_por_dia: int
    intervalo_minimo_min: int
    dias_ativos: list[int]


class ControleDaFilaModel(BaseModel):
    """Quanto a fila pode crescer e até onde o ritmo sobe para baixá-la (RN-84)."""

    ligado: bool
    meta_dias: int
    maximo_por_dia: int
    intervalo_extra_min: int


class DestinoEscalonadoResponse(BaseModel):
    destino: str
    rotulo: str
    parametros: ParametrosDoDestinoModel
    padrao: ParametrosDoDestinoModel
    personalizado: bool
    fila: ControleDaFilaModel | None = None
    fila_padrao: ControleDaFilaModel | None = None


class EscalonamentoResponse(BaseModel):
    faixas: list[FaixaDoPublicoModel]
    faixas_padrao: list[FaixaDoPublicoModel]
    publico_personalizado: bool
    dias_da_semana: list[str]
    destinos: list[DestinoEscalonadoResponse]


class ReferenciaDoPublicoRequest(BaseModel):
    faixas: list[FaixaDoPublicoModel]


class SugestaoDeBlocosResponse(BaseModel):
    blocos: list[str]


class ResultadoDaFaixa(BaseModel):
    """`diferenca`, `minimo` e `maximo` em % sobre o conjunto; nulos sem amostra que baste."""

    model_config = ConfigDict(from_attributes=True)

    situacao: Situacao
    videos: int
    dias: int
    diferenca: float | None
    minimo: float | None
    maximo: float | None


class DesempenhoDaHora(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    inicio: int
    fim: int
    resultado: ResultadoDaFaixa
    # Na faixa de várias horas, as que tiveram vídeo; das outras não se sabe nada.
    horas_usadas: list[int]


class DesempenhoDosDias(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    dias_da_semana: list[int]
    resultado: ResultadoDaFaixa


class DesempenhoDoCanal(BaseModel):
    """`sem_base` e `hora_incerta` são vídeos medidos que ficaram fora da conta."""

    videos: int
    sem_base: int
    hora_incerta: int
    dias_da_medida: int
    horas: list[DesempenhoDaHora]
    dias: list[DesempenhoDosDias]


class EstudoExterno(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    fonte: str
    url: str
    lido_em: date
    resumo: str
    frequencia: str


class SugestaoDoDestino(BaseModel):
    destino: str
    parametros: ParametrosDoDestinoModel
    origem: Origem
    # A grade é a do YouTube: para as outras redes, só aproxima.
    grade_aproximada: bool
    # Nulo nas redes de que o app não lê desempenho.
    canal: DesempenhoDoCanal | None
    estudo: EstudoExterno
    # RN-84: até quantos por dia com a fila grande; nulos com o controle da fila desligado.
    maximo_hoje: int | None
    maximo_sugerido: int | None


class SugestoesResponse(BaseModel):
    destinos: list[SugestaoDoDestino]


def _para_response(descrito: escalonamento_settings.EscalonamentoDescrito) -> EscalonamentoResponse:
    return EscalonamentoResponse(
        faixas=[FaixaDoPublicoModel(**f) for f in descrito.faixas],
        faixas_padrao=[FaixaDoPublicoModel(**f) for f in descrito.faixas_padrao],
        publico_personalizado=descrito.publico_personalizado,
        dias_da_semana=list(descrito.dias_da_semana),
        destinos=[
            DestinoEscalonadoResponse(
                destino=d.destino,
                rotulo=d.rotulo,
                parametros=ParametrosDoDestinoModel(**d.parametros),
                padrao=ParametrosDoDestinoModel(**d.padrao),
                personalizado=d.personalizado,
                fila=ControleDaFilaModel(**d.fila),
                fila_padrao=ControleDaFilaModel(**d.fila_padrao),
            )
            for d in descrito.destinos
        ],
    )


@router.get("", response_model=EscalonamentoResponse)
async def ver_escalonamento():
    return _para_response(escalonamento_settings.descrever())


@router.put("/publico", response_model=EscalonamentoResponse)
async def definir_publico(body: ReferenciaDoPublicoRequest):
    faixas = [f.model_dump() for f in body.faixas]
    return _para_response(escalonamento_settings.definir_referencia(faixas))


@router.put("/destinos/{destino}", response_model=EscalonamentoResponse)
async def definir_destino(destino: str, body: ParametrosDoDestinoModel):
    return _para_response(escalonamento_settings.definir_parametros(destino, body.model_dump()))


@router.put("/destinos/{destino}/fila", response_model=EscalonamentoResponse)
async def definir_fila(destino: str, body: ControleDaFilaModel):
    return _para_response(
        escalonamento_settings.definir_controle_da_fila(destino, body.model_dump())
    )


@router.get("/destinos/{destino}/sugestao", response_model=SugestaoDeBlocosResponse)
async def sugerir_blocos(destino: str):
    """Os mesmos N blocos do destino, realinhados à janela forte do público."""
    return {"blocos": escalonamento_settings.sugerir_blocos_do_canal(destino)}


@router.get("/sugestoes", response_model=SugestoesResponse)
async def ver_sugestoes():
    """Os horários sugeridos para cada rede, com a origem e o que a sustenta (RN-86)."""
    return SugestoesResponse(
        destinos=[
            SugestaoDoDestino(
                destino=s.destino,
                parametros=ParametrosDoDestinoModel(
                    **escalonamento_settings.parametros_para_dict(s.parametros)
                ),
                origem=s.origem,
                grade_aproximada=s.grade_aproximada,
                canal=DesempenhoDoCanal(
                    videos=s.canal.desempenho.videos,
                    sem_base=s.canal.desempenho.sem_base,
                    hora_incerta=s.canal.hora_incerta,
                    dias_da_medida=s.canal.dias_da_medida,
                    horas=[DesempenhoDaHora.model_validate(h) for h in s.canal.desempenho.horas],
                    dias=[DesempenhoDosDias.model_validate(d) for d in s.canal.desempenho.dias],
                )
                if s.canal
                else None,
                estudo=EstudoExterno.model_validate(s.estudo),
                maximo_hoje=s.maximo_hoje,
                maximo_sugerido=s.maximo_sugerido,
            )
            for s in await sugestao_de_horarios.sugerir_por_rede()
        ]
    )


@router.post("/reset/{chave}", response_model=EscalonamentoResponse)
async def resetar(chave: str):
    return _para_response(escalonamento_settings.resetar(chave))
