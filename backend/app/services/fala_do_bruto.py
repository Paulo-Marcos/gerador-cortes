"""A fala no tempo do bruto que está em disco (RN-73).

A `transcricao_final` do corte segue os trechos de AGORA: remover um pedaço a refaz na hora,
e o vídeo só muda quando o bruto é gerado de novo. Nesse intervalo, quem a lê para falar do
vídeo (a legenda, o post, a capa, a sugestão de shorts) recebia outra fala. Aqui ela sai das
falas da live com os trechos gravados ao lado do bruto.
"""

from __future__ import annotations

import json
from pathlib import Path

from app.core.channel_paths import resolver_do_projeto
from app.infrastructure import trechos_do_bruto
from app.models import Corte, Projeto
from app.services.timeline_math import TimelineMath
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


async def ler_fala(db: AsyncSession, corte: Corte) -> list[dict]:
    """As falas do bruto; sem bruto, ou sem o registro dele (D-1027), a transcrição do corte."""
    bruto = bruto_em_disco(corte.arquivo_clip_path, corte.projeto_id)
    trechos = trechos_do_bruto.ler_trechos(bruto) if bruto else None
    if trechos:
        da_live = select(Projeto.transcricao_raw).where(Projeto.id == corte.projeto_id)
        falas = _falas_dos_trechos(_json_lista(await db.scalar(da_live)), trechos)
        if falas:
            return falas
    return _json_lista(corte.transcricao_final)


def bruto_em_disco(clip_path: str | None, projeto_id: str) -> Path | None:
    if not clip_path:
        return None
    caminho = resolver_do_projeto(clip_path, projeto_id)
    return caminho if caminho.is_file() else None


def _falas_dos_trechos(da_live: list[dict], trechos: list[tuple[float, float]]) -> list[dict]:
    # Import tardio: `services.corte` importa a cadeia dos shorts, e o topo criaria ciclo.
    from app.services.corte import falas_da_live

    comeca, acaba = min(i for i, _ in trechos), max(f for _, f in trechos)
    mantidos = [{"start": inicio, "end": fim} for inicio, fim in trechos]
    return TimelineMath.recalcular_transcricao(falas_da_live(da_live, comeca, acaba), mantidos)


def _json_lista(bruto: str | None) -> list[dict]:
    try:
        dados = json.loads(bruto or "[]")
    except (TypeError, ValueError):
        return []
    return dados if isinstance(dados, list) else []
