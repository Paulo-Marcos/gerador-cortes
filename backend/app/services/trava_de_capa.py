"""A trava de capa (RN-51) aplicada: quem forçou fica registrado (#566).

A regra é de `domain/publicacao/trava_de_capa`; aqui ficam a gravação e a ponte
com a validação do YouTube longo, que já conferia a thumbnail (D-363).
"""

from __future__ import annotations

import logging
import uuid

from app.database import AsyncSessionLocal
from app.domain.publicacao.trava_de_capa import YOUTUBE_LONGO, exigir_capa
from app.models import PublicacaoSemCapa

logger = logging.getLogger(__name__)

THUMBNAIL = "thumbnail"
SEM_CAPA_GRAVADA = "thumbnail ausente"


async def conferir(
    destino: str, alvo_tipo: str, alvo_id: str, *, tem_capa: bool, sem_capa: bool, motivo: str = ""
) -> None:
    """Barra o envio sem capa; o que o operador forçou, grava."""
    if not exigir_capa(destino, tem_capa=tem_capa, forcado=sem_capa, motivo=motivo):
        return
    async with AsyncSessionLocal() as db, db.begin():
        db.add(
            PublicacaoSemCapa(
                id=str(uuid.uuid4()), alvo_tipo=alvo_tipo, alvo_id=alvo_id, destino=destino
            )
        )
    logger.info("[Publicacao] %s %s vai sem capa ao %s", alvo_tipo, alvo_id[:8], destino)


async def conferir_no_youtube(corte_id: str, validacao: dict, *, sem_capa: bool) -> dict:
    """A validação do corte (D-363) com a capa decidida pela RN-51.

    Faltando mais que a capa, o relatório segue inteiro: recusar só pela capa
    esconderia do operador as outras pendências, e forçar não as dispensa.
    """
    reprovadas = [c for c in validacao.get("checagens", []) if not c["ok"] and c["bloqueante"]]
    capa = next((c for c in reprovadas if c["id"] == THUMBNAIL), None)
    if capa is None:
        return validacao
    if len(reprovadas) == 1:
        detalhe = capa.get("detalhe", "")
        motivo = "" if detalhe == SEM_CAPA_GRAVADA else detalhe
        await conferir(
            YOUTUBE_LONGO, "corte", corte_id, tem_capa=False, sem_capa=sem_capa, motivo=motivo
        )
        return {**validacao, "ok": True, "bloqueado": False, "pendencias": []}
    if not sem_capa:
        return validacao
    pendencias = [c["label"] for c in reprovadas if c is not capa]
    return {**validacao, "pendencias": pendencias}
