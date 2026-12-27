"""Schemas do palco padrão dos shorts e da sua cascata (RN-81)."""

from typing import Literal

from app.routers.resposta_api import RespostaApi
from pydantic import BaseModel


class PresetDisponivel(RespostaApi):
    id: str
    nome: str


class PalcoResolvidoResponse(PresetDisponivel):
    """Um palco e o nível que o escolheu; tudo vazio quando ninguém escolheu."""

    origem: Literal["live", "canal", ""]


class PalcoPadraoResponse(RespostaApi):
    # A escolha do PRÓPRIO corte; vazio = herda.
    palco_padrao: str
    # O nome do palco que vale.
    nome: str
    # O que vale quando o corte não escolhe: o da live, senão o do canal.
    herda: PalcoResolvidoResponse
    da_live: str
    do_canal: str
    # O corte tem nome, @ ou cabeçalho próprios por cima do palco.
    ajustes_do_corte: bool
    disponiveis: list[PresetDisponivel]
    # Quantos trechos já têm palco próprio — e não seguem o padrão.
    customizados: int


class PalcoPadraoAcimaResponse(RespostaApi):
    # "" = este nível não tem palco padrão: vale o de cima.
    preset_id: str


class PalcoPadraoAcimaRequest(BaseModel):
    preset_id: str = ""
