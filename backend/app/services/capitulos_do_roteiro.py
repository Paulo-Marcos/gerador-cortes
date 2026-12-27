"""Os capítulos do vídeo montado: as perguntas do roteiro, onde cada passagem começa (RN-77).

A IA só vê a fala emendada, e adivinhava onde o assunto muda. No vídeo montado isso se sabe:
o operador escolheu as passagens e escreveu a pergunta que cada uma responde.
"""

from __future__ import annotations

from typing import Any

from app.database import AsyncSessionLocal
from app.domain.compartilhado.tempo_da_live import Trecho
from app.domain.corte.capitulos import (
    CapituloNaLive,
    capitulos_no_video,
    problemas_da_lista,
    tempo_do_capitulo,
)
from app.domain.passagem.video_montado import VideoMontado
from app.models import Corte, Projeto
from app.services import montagens
from app.services.capitulos_do_corte import PRESOS_NA_FALA, RECUSA, TRECHOS_LIDOS
from app.services.regioes_do_bruto import trechos_de_agora, trechos_de_hoje


async def com_os_capitulos_do_roteiro(
    corte: Corte, projeto: Projeto, resultado: dict[str, Any]
) -> dict[str, Any]:
    """O resultado da IA com os capítulos do roteiro, quando o YouTube os mostraria.

    Roteiro com poucas perguntas, ou passagem curta demais: valem os da IA.
    """
    presos = await presos_do_roteiro(corte, projeto)
    if not presos:
        return resultado
    trechos = _trechos(corte)
    do_roteiro = [
        {"inicio": tempo_do_capitulo(c.inicio_seg), "titulo": c.titulo}
        for c in capitulos_no_video(presos, trechos)
    ]
    return {
        **resultado,
        "chapters": do_roteiro,
        TRECHOS_LIDOS: trechos,
        PRESOS_NA_FALA: presos,
        RECUSA: "",
    }


async def presos_do_roteiro(corte: Corte, projeto: Projeto) -> list[CapituloNaLive]:
    """As perguntas e o que cada uma cobre; vazio na live comum, ou se o YouTube as recusaria."""
    if not projeto.montagem:
        return []
    montado = await _com_as_perguntas_de_agora(VideoMontado.do_json(projeto.montagem))
    trechos = _trechos(corte)
    presos = [CapituloNaLive(p, ((inicio, fim),)) for p, inicio, fim in montado.perguntas]
    capitulos = capitulos_no_video(presos, trechos)
    if not capitulos or problemas_da_lista(capitulos, sum(fim - ini for ini, fim in trechos)):
        return []
    return presos


def _trechos(corte: Corte) -> list[Trecho]:
    return trechos_de_agora(corte) or trechos_de_hoje(corte)


async def vem_do_roteiro(corte_id: str) -> bool:
    """Se os capítulos deste corte são as perguntas do roteiro, e não os da IA."""
    async with AsyncSessionLocal() as db:
        corte = await db.get(Corte, corte_id)
        projeto = await db.get(Projeto, corte.projeto_id) if corte else None
    if corte is None or projeto is None:
        return False
    return bool(await presos_do_roteiro(corte, projeto))


async def _com_as_perguntas_de_agora(montado: VideoMontado) -> VideoMontado:
    """A pergunta mudada depois de gerar não refaz o vídeo, mas vale para o capítulo."""
    async with AsyncSessionLocal() as db:
        itens = await montagens.roteiro_de_agora(db, montado.tema_id)
    if not montado.e_de(montado.tema_id, itens):
        return montado
    return VideoMontado(montado.tema_id, montado.tema, itens)
