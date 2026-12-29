"""Junta o que a sugestão de horários precisa: o ritmo de cada rede, a grade e o desempenho (RN-86).

Só lê e devolve; quem aceita a sugestão é o operador, na tela de Canais.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.compartilhado.plataforma import Plataforma
from app.domain.publicacao.escalonamento import (
    DESTINOS_ESCALONADOS,
    PADRAO_DO_PUBLICO,
    ParametrosDoDestino,
)
from app.domain.publicacao.estudos_de_horario import ESTUDOS, Estudo
from app.domain.publicacao.frente_ao_canal import TipoDeVideo
from app.domain.publicacao.sugestao_de_horarios import Origem, sugerir_horarios
from app.services import desempenho_por_horario
from app.services.canal import escalonamento_settings
from app.services.desempenho_por_horario import LeituraDoCanal

# A grade do público vem do YouTube; no Instagram ela só aproxima, mesmo com desempenho lido.
_FORMATO_NO_YOUTUBE = {"youtube": TipoDeVideo.CORTE, "youtube_shorts": TipoDeVideo.SHORT}

_OUTRA_FILA_DA_CONTA = {"tiktok": "tiktok_horizontal", "tiktok_horizontal": "tiktok"}


@dataclass(frozen=True)
class SugestaoDaRede:
    destino: str
    parametros: ParametrosDoDestino
    origem: Origem
    grade_aproximada: bool
    canal: LeituraDoCanal | None
    estudo: Estudo


async def _ler_o_canal(destino: str) -> LeituraDoCanal | None:
    """O desempenho do canal na rede, ou `None` nas que o app não lê."""
    if destino == Plataforma.INSTAGRAM_REELS.value:
        return await desempenho_por_horario.ler_reels()
    formato = _FORMATO_NO_YOUTUBE.get(destino)
    return await desempenho_por_horario.ler(formato) if formato else None


async def sugerir_por_rede() -> list[SugestaoDaRede]:
    grade = escalonamento_settings.referencia_gravada()
    sugestoes = []
    for destino in DESTINOS_ESCALONADOS:
        canal = await _ler_o_canal(destino)
        outra = _OUTRA_FILA_DA_CONTA.get(destino)
        sugestao = sugerir_horarios(
            escalonamento_settings.resolver_parametros(destino),
            estudo=ESTUDOS[destino].faixas,
            grade=grade,
            # Lida no YouTube: nas outras redes, o estudo da própria rede diz mais.
            grade_padrao=PADRAO_DO_PUBLICO if destino in _FORMATO_NO_YOUTUBE else None,
            desempenho=canal.desempenho if canal else None,
            outra_fila=escalonamento_settings.resolver_parametros(outra) if outra else None,
        )
        sugestoes.append(
            SugestaoDaRede(
                destino=destino,
                parametros=sugestao.parametros,
                origem=sugestao.origem,
                grade_aproximada=destino not in _FORMATO_NO_YOUTUBE,
                canal=canal,
                estudo=ESTUDOS[destino],
            )
        )
    return sugestoes
