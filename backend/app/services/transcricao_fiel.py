"""Serviço de transcrição fiel — escolhe a fonte das palavras do short (D-461).

Duas fontes, uma preferência clara:

  1. **ASR local** sobre o áudio do bruto — grafia correta, timing por palavra.
  2. **Auto-legenda do YouTube** (as falas do bruto em disco, que já trazem
     `palavras` com `inicio_seg` desde a D-337) — retaguarda quando o ASR não está
     instalado ou falhou.

Quem consome recebe `Palavra` nos dois casos e não sabe de onde veio. A fonte
usada volta no resultado só para o operador entender a qualidade que está vendo.

O áudio que o ASR analisa é o do BRUTO, então os tempos já nascem na timeline certa
(D-454). Os da auto-legenda são planejados, e passam por `alinhar_ao_bruto` antes de sair.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from app.database import AsyncSessionLocal
from app.domain.short.transcricao_fiel import (
    Palavra,
    alinhar_ao_bruto,
    normalizar_palavras,
    palavras_de_segmentos,
)
from app.infrastructure import asr_local, trechos_do_bruto
from app.models import Corte
from app.services.fala_do_bruto import bruto_em_disco, ler_fala

logger = logging.getLogger(__name__)

FONTE_ASR = "asr_local"
FONTE_AUTO_LEGENDA = "auto_legenda"


@dataclass(frozen=True)
class TranscricaoFiel:
    """As palavras do bruto e de onde elas vieram."""

    palavras: list[Palavra]
    fonte: str

    @property
    def total(self) -> int:
        return len(self.palavras)


async def obter_do_corte(corte_id: str, *, permitir_asr: bool = True) -> TranscricaoFiel:
    """Palavras com tempo do bruto do corte, pela melhor fonte disponível.

    Levanta `LookupError` quando o corte não existe. NUNCA levanta por causa do
    ASR: sem ele, a auto-legenda assume.

    `permitir_asr=False` corta a fonte 1 e vai direto à auto-legenda. Existe
    para quem precisa de resposta AGORA: o ASR roda o modelo inteiro sobre o
    áudio do bruto e leva minutos, o que serve a um render mas congelaria uma
    tela que só quer mostrar a prévia (D-479). A `fonte` no resultado diz ao
    operador qual qualidade ele está vendo.
    """
    async with AsyncSessionLocal() as db:
        corte = await db.get(Corte, corte_id)
        if not corte:
            raise LookupError(f"Corte {corte_id!r} nao encontrado")
        bruto = bruto_em_disco(corte.arquivo_clip_path, corte.projeto_id)
        falas = await ler_fala(db, corte)
        duracao_real = float(corte.duracao_clip_seg or 0.0)
        offset_do_corte = int(corte.audio_offset_ms or 0)

    if bruto is not None and permitir_asr:
        palavras_asr = await asr_local.transcrever_palavras(bruto)
        if palavras_asr:
            return TranscricaoFiel(normalizar_palavras(palavras_asr), FONTE_ASR)

    palavras = palavras_de_segmentos(falas)
    if bruto is not None:
        gravado = trechos_do_bruto.ler_audio_offset_ms(bruto)
        palavras = alinhar_ao_bruto(
            palavras,
            duracoes=trechos_do_bruto.ler(bruto) or [],
            duracao_real_seg=duracao_real,
            audio_offset_ms=offset_do_corte if gravado is None else gravado,
        )
    logger.info(
        "[TranscricaoFiel] corte=%s fonte=%s palavras=%d",
        corte_id[:8],
        FONTE_AUTO_LEGENDA,
        len(palavras),
    )
    return TranscricaoFiel(palavras, FONTE_AUTO_LEGENDA)
