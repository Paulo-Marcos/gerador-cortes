"""O que o resumo usa da live: as falas que valem e o que já se sabe dela (RN-93)."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.compartilhado.erros import NaoEncontrado
from app.domain.compartilhado.fala_da_live import Fala
from app.domain.compartilhado.time_convert import seg_to_hms_short
from app.domain.compartilhado.url_do_youtube import id_do_video
from app.domain.corte.juncao_cortes import ORIGEM_VAO
from app.domain.corte.segment_calculator import calcular_segmentos, normalizar_desvio
from app.domain.passagem.passagem_guardada import Intervalo
from app.domain.passagem.resumo_da_live import TIRADO_CURTO_SEG, tirar_as_recusadas
from app.domain.projeto.falas_da_live import separar_em_falas
from app.models import AssuntoDaLive, Corte, StatusCorte
from app.services.assuntos_da_live import exigir_transcricao
from app.services.ciclo_de_vida import live_a_analisar
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

_REVISADOS = (StatusCorte.APROVADO, StatusCorte.PROCESSADO)


@dataclass(frozen=True)
class LiveDoResumo:
    """Lida antes de soltar o banco: a IA leva minutos (ADR-0016)."""

    projeto_id: str
    video_id: str
    titulo: str
    data: str
    duracao_seg: int
    transcricao: list[dict]
    # Sem as que o operador recusou.
    falas: list[Fala]
    # O que o operador já aprovou e os assuntos do mapa, para a IA se situar.
    sinais: str


async def ler_a_live(db: AsyncSession, projeto_id: str) -> LiveDoResumo:
    projeto = await live_a_analisar(db, projeto_id)
    if projeto is None:
        raise NaoEncontrado("Projeto não encontrado")
    transcricao = exigir_transcricao(projeto)
    cortes = (
        await db.scalars(
            select(Corte).where(Corte.projeto_id == projeto_id).order_by(Corte.inicio_seg)
        )
    ).all()
    assuntos = (
        await db.scalars(
            select(AssuntoDaLive)
            .where(AssuntoDaLive.projeto_id == projeto_id)
            .order_by(AssuntoDaLive.inicio_seg)
        )
    ).all()
    recusados, mantidos = _decisoes(cortes)
    return LiveDoResumo(
        projeto_id,
        id_do_video(projeto.youtube_url),
        projeto.titulo_live or "",
        projeto.data_live or "",
        projeto.duracao_segundos or 0,
        transcricao,
        tirar_as_recusadas(separar_em_falas(transcricao), recusados, mantidos),
        _sinais(cortes, assuntos),
    )


def _decisoes(cortes: Sequence[Corte]) -> tuple[list[Intervalo], list[Intervalo]]:
    """O que o operador recusou na live, e o que os cortes de pé mantêm."""
    recusados: list[Intervalo] = []
    mantidos: list[Intervalo] = []
    for corte in cortes:
        if corte.status == StatusCorte.REJEITADO:
            recusados.append(Intervalo(corte.inicio_seg, corte.fim_seg))
            continue
        desvios = [normalizar_desvio(d) for d in json.loads(corte.desvios or "[]")]
        mantidos += [
            Intervalo(s["start"], s["end"])
            for s in calcular_segmentos(corte.inicio_seg, corte.fim_seg, desvios, fallback=False)
        ]
        recusados += [
            Intervalo(d["inicio_seg"], d["fim_seg"])
            for d in desvios
            if _foi_recusado(d, corte) and d["fim_seg"] - d["inicio_seg"] >= TIRADO_CURTO_SEG
        ]
    return recusados, mantidos


def _foi_recusado(desvio: dict, corte: Corte) -> bool:
    """No corte que ninguém revisou, o trecho a remover é só sugestão da IA, a não ser o
    que o operador marcou. O vão de uma junção nunca foi recusado: só não era corte."""
    origem = desvio.get("origem")
    return origem == "manual" or (corte.status in _REVISADOS and origem != ORIGEM_VAO)


def _sinais(cortes: Sequence[Corte], assuntos: Sequence[AssuntoDaLive]) -> str:
    """Só o que alguém decidiu ou que o app já mostra: nota da IA sobre corte não entra."""
    aprovados = [
        f"- {_de_a(c)} {c.titulo_proposto}{' (destaque do operador)' if c.is_fire else ''}"
        for c in cortes
        if c.status in _REVISADOS
    ]
    mapa = [f"- {_de_a(a)} {a.titulo}" for a in assuntos]
    blocos = (
        ("CORTES QUE O OPERADOR APROVOU: pista do que importa, não uma lista a seguir", aprovados),
        ("ASSUNTOS DA LIVE", mapa),
    )
    return "".join(
        "\n".join([f"=== {titulo} ===", *linhas, "", ""]) for titulo, linhas in blocos if linhas
    )


def _de_a(pedaco: Corte | AssuntoDaLive) -> str:
    return f"{seg_to_hms_short(pedaco.inicio_seg)} a {seg_to_hms_short(pedaco.fim_seg)}:"
