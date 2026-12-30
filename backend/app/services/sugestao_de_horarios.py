"""Junta o que a sugestão de horários precisa: o ritmo de cada rede, a grade e o desempenho (RN-86).

Só lê e devolve; quem aceita a sugestão é o operador, na tela de Canais.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime

from app.domain.compartilhado.erros import PedidoInvalido
from app.domain.compartilhado.plataforma import Plataforma
from app.domain.publicacao.escalonamento import (
    DESTINOS_ESCALONADOS,
    PADRAO_DO_PUBLICO,
    ParametrosDoDestino,
)
from app.domain.publicacao.estudos_de_horario import ESTUDOS, Estudo
from app.domain.publicacao.frente_ao_canal import TipoDeVideo
from app.domain.publicacao.ritmo_da_fila import FilaVizinha, ritmo_possivel
from app.domain.publicacao.sugestao_de_horarios import Origem, sugerir_horarios
from app.services import desempenho_por_horario, sincronizacao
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
    # Com a fila grande (RN-84), até quantos por dia cabem; nulos com o controle desligado.
    maximo_hoje: int | None
    maximo_sugerido: int | None


def _maximo_com_a_fila_grande(
    ritmo: ParametrosDoDestino, atual: ParametrosDoDestino, outra: ParametrosDoDestino | None
) -> int | None:
    """Até onde o ritmo sobe com estes blocos: blocos próximos não deixam vaga para os extras."""
    if atual.fila is None:
        return None
    return ritmo_possivel(
        atual.fila.maximo_por_dia,
        replace(ritmo, fila=atual.fila),
        escalonamento_settings.resolver_referencia(),
        agora=datetime.now().astimezone(),
        vizinha=FilaVizinha(parametros=outra),
    )


async def _ler_o_canal(destino: str) -> LeituraDoCanal | None:
    """O desempenho do canal na rede, ou `None` nas que o app não lê."""
    if destino == Plataforma.INSTAGRAM_REELS.value:
        return await desempenho_por_horario.ler_reels()
    formato = _FORMATO_NO_YOUTUBE.get(destino)
    return await desempenho_por_horario.ler(formato) if formato else None


async def sugerir_por_rede() -> list[SugestaoDaRede]:
    # Os horários são do canal escolhido, e o banco aberto ainda é o do anterior.
    if sincronizacao.canal_no_disco() != sincronizacao.canal_do_processo():
        raise PedidoInvalido("O canal foi trocado. Reinicie o app para ver as sugestões dele.")
    grade = escalonamento_settings.referencia_gravada()
    sugestoes = []
    for destino in DESTINOS_ESCALONADOS:
        canal = await _ler_o_canal(destino)
        atual = escalonamento_settings.resolver_parametros(destino)
        par = _OUTRA_FILA_DA_CONTA.get(destino)
        outra = escalonamento_settings.resolver_parametros(par) if par else None
        sugestao = sugerir_horarios(
            atual,
            estudo=ESTUDOS[destino].faixas,
            grade=grade,
            # Lida no YouTube: nas outras redes, o estudo da própria rede diz mais.
            grade_padrao=PADRAO_DO_PUBLICO if destino in _FORMATO_NO_YOUTUBE else None,
            desempenho=canal.desempenho if canal else None,
            outra_fila=outra,
        )
        # A outra fila da conta ocupa o dia inteiro: não há hora a sugerir.
        if not sugestao.parametros.blocos:
            continue
        sugestoes.append(
            SugestaoDaRede(
                destino=destino,
                parametros=sugestao.parametros,
                origem=sugestao.origem,
                grade_aproximada=destino not in _FORMATO_NO_YOUTUBE,
                canal=canal,
                estudo=ESTUDOS[destino],
                maximo_hoje=_maximo_com_a_fila_grande(atual, atual, outra),
                maximo_sugerido=_maximo_com_a_fila_grande(sugestao.parametros, atual, outra),
            )
        )
    return sugestoes
