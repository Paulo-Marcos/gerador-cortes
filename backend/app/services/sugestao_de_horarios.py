"""Junta o que a sugestão de horários precisa: o ritmo de cada rede, a grade e o desempenho (RN-86).

Só lê e devolve; quem aceita a sugestão é o operador, na tela de Canais.
"""

from __future__ import annotations

from dataclasses import dataclass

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

# As redes de que o app lê desempenho, e o formato de cada uma.
_FORMATO = {"youtube": TipoDeVideo.CORTE, "youtube_shorts": TipoDeVideo.SHORT}

_OUTRA_FILA_DA_CONTA = {"tiktok": "tiktok_horizontal", "tiktok_horizontal": "tiktok"}


@dataclass(frozen=True)
class SugestaoDaRede:
    destino: str
    parametros: ParametrosDoDestino
    origem: Origem
    grade_aproximada: bool
    canal: LeituraDoCanal | None
    estudo: Estudo


async def sugerir_por_rede() -> list[SugestaoDaRede]:
    grade = escalonamento_settings.referencia_gravada()
    sugestoes = []
    for destino in DESTINOS_ESCALONADOS:
        formato = _FORMATO.get(destino)
        canal = await desempenho_por_horario.ler(formato) if formato else None
        outra = _OUTRA_FILA_DA_CONTA.get(destino)
        sugestao = sugerir_horarios(
            escalonamento_settings.resolver_parametros(destino),
            estudo=ESTUDOS[destino].faixas,
            grade=grade,
            # Lida no YouTube: nas outras redes, o estudo da própria rede diz mais.
            grade_padrao=PADRAO_DO_PUBLICO if formato else None,
            desempenho=canal.desempenho if canal else None,
            outra_fila=escalonamento_settings.resolver_parametros(outra) if outra else None,
        )
        sugestoes.append(
            SugestaoDaRede(
                destino=destino,
                parametros=sugestao.parametros,
                origem=sugestao.origem,
                grade_aproximada=formato is None,
                canal=canal,
                estudo=ESTUDOS[destino],
            )
        )
    return sugestoes
