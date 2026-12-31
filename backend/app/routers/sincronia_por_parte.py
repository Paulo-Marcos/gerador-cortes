"""Router: a sincronia por parte do corte (RN-64).

As partes ajustadas à mão viajam no próprio corte (`PATCH /cortes/{id}`); aqui a tela lê
o que a medida automática achou.
"""

from typing import Literal

from app.routers.resposta_api import RespostaApi, RespostaComCamposOpcionais
from app.services import conferencia_do_bruto, parecer_da_sincronia, sincronia_por_parte
from fastapi import APIRouter

router = APIRouter()


class IntervaloDaLive(RespostaApi):
    inicio_seg: float
    fim_seg: float


class ParteAutomatica(IntervaloDaLive):
    """Um degrau da medida dentro do corte, e os trechos do bruto que ele corrige."""

    camada: Literal["webcam", "tela"]
    atraso_ms: int
    trechos: list[IntervaloDaLive]
    no_bruto: bool


class RetanguloDaCamada(RespostaApi):
    """Posição no quadro, em frações de 0 a 1."""

    x: float
    y: float
    w: float
    h: float


class CaixasDasCamadas(RespostaApi):
    webcam: RetanguloDaCamada
    tela: RetanguloDaCamada


class WebcamAtrasada(IntervaloDaLive):
    """A live inteira com a webcam atrasada. O valor é aproximado; se o próximo bruto o
    corrige, está em `proximo_bruto`."""

    atraso_ms: int
    # O degrau ali, por cima do atraso geral: o que o bruto corrige se este for recusado.
    ja_corrige_ms: int


class CorrecaoDaWebcam(IntervaloDaLive):
    atraso_ms: int


class SincroniaDoCorteResponse(RespostaComCamposOpcionais):
    medida: Literal["sem_medida", "sem_sinal", "medida"]
    caixas: CaixasDasCamadas
    automaticas: list[ParteAutomatica]
    # Vem sempre; opcional no contrato porque as medidas dos testes travados não o trazem.
    webcam_atrasada: list[WebcamAtrasada] | None = None
    # O que o próximo bruto corrige sozinho, antes das partes à mão, e se o do disco já saiu
    # assim (RN-56). Opcionais pelo mesmo motivo.
    proximo_bruto: list[CorrecaoDaWebcam] | None = None
    bruto_corrigido: bool | None = None


class ConferenciaDoBruto(RespostaApi):
    """A correção automática que o bruto trouxe, e se ele ficou no tempo (RN-56)."""

    situacao: Literal["conferindo", "no_tempo", "fora", "nao_deu"]
    aplicado_ms: int
    sobra_ms: int
    # No tempo do bruto: onde tocar para conferir de ouvido.
    trecho_seg: float
    # O mesmo instante na live: onde a fase 1 abre para acertar à mão.
    trecho_na_live_seg: float | None
    visto: bool
    # O "não deu" de uma medição que falhou ou parou no meio, e não o de pouca fala.
    interrompida: bool


class MedicaoDoBruto(RespostaApi):
    situacao: Literal["conferindo", "no_tempo", "fora", "nao_deu"]
    sobra_ms: int
    interrompida: bool
    # Só na medição do bruto que o app não corrigiu: em quantas janelas havia rosto no lugar da webcam.
    janelas_com_rosto: int | None
    janelas_medidas: int | None


class FaltaDeSinal(RespostaApi):
    """Por que a medida da live não conseguiu comparar a boca com a voz."""

    motivo: Literal["live_curta", "pouco_rosto", "sem_par", "instavel"]
    janelas_com_rosto: int
    janelas_medidas: int
    # O recorte da webcam da live não é mais o que se mediu: o próximo bruto mede de novo.
    webcam_da_live_mudou: bool
    corte_tem_outro_lugar: bool


class ParecerDaSincronia(RespostaApi):
    """O que o app concluiu da sincronia deste bruto, corrigido ou não (RN-56)."""

    base: Literal[
        "a_mao_pendente",
        "corrigido",
        "a_mao",
        "montado",
        "antigo",
        "sem_a_correcao",
        "sem_medida",
        "sem_sinal",
        "nao_mexeu",
        "sem_atraso",
    ]
    # O que se corrigiu, o que o próximo bruto corrige ou o que se mediu, conforme a base.
    atraso_ms: int
    # Só ela sustenta "no tempo": mede a boca e a voz no próprio bruto.
    medicao: MedicaoDoBruto | None
    pode_medir: bool
    curto_para_medir: bool
    falta_de_sinal: FaltaDeSinal | None
    trecho_seg: float
    trecho_na_live_seg: float | None


@router.get("/{corte_id}", response_model=SincroniaDoCorteResponse)
async def obter_sincronia(corte_id: str):
    return await sincronia_por_parte.obter_sincronia_do_corte(corte_id)


@router.get("/{corte_id}/conferencia", response_model=ConferenciaDoBruto | None)
async def obter_conferencia(corte_id: str):
    return await conferencia_do_bruto.obter_conferencia(corte_id)


@router.post("/{corte_id}/conferencia/visto", response_model=ConferenciaDoBruto | None)
async def marcar_conferencia_como_vista(corte_id: str):
    return await conferencia_do_bruto.marcar_como_visto(corte_id)


@router.get("/{corte_id}/parecer", response_model=ParecerDaSincronia | None)
async def obter_parecer(corte_id: str):
    return await parecer_da_sincronia.obter_parecer(corte_id)


@router.post("/{corte_id}/parecer/medir", response_model=ParecerDaSincronia | None)
async def medir_o_bruto(corte_id: str):
    return await parecer_da_sincronia.medir_o_bruto(corte_id)
