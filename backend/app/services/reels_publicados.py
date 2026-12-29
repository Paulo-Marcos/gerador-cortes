"""O id da mídia de cada Reel que o app publica pela API (RN-87)."""

from __future__ import annotations

import logging
from datetime import datetime

from app.database import AsyncSessionLocal
from app.models import ReelDoInstagram

logger = logging.getLogger(__name__)


async def anotar_reel_publicado(resultado: dict, conta_id: str, short_id: str) -> None:
    """Guarda qual mídia nasceu de qual short. O Reel já está no ar: nada aqui vira erro.

    Se não gravar, a leitura diária ainda encontra o Reel na lista da conta; o que se
    perde é, no máximo, a ligação com o short.
    """
    if not resultado.get("video_id"):
        return
    try:
        async with AsyncSessionLocal() as db, db.begin():
            await db.merge(
                ReelDoInstagram(
                    midia_id=resultado["video_id"],
                    conta_id=conta_id,
                    short_id=short_id,
                    permalink=resultado["url"],
                    publicado_em=datetime.utcnow(),
                )
            )
    except Exception as exc:  # noqa: BLE001 — repetir o envio publicaria em dobro
        logger.warning("[Instagram] não anotei a mídia %s: %s", resultado["video_id"], exc)
