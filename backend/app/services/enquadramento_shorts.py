"""Enquadrar o short pelo rosto de quem fala (D-477).

Orquestra três peças que já existiam separadas: onde está o bruto, quais
instantes amostrar (`domain/enquadramento_rosto`) e quem detecta
(`infrastructure/detector_rosto`).

## Por que o resultado é APLICADO, e não só sugerido

O foco horizontal é um número entre 0 e 1 — não há como julgá-lo lendo. O
operador julga vendo a janela 9:16 se mover sobre o quadro, e para ver isso o
valor precisa estar gravado. Desfazer é um clique nos botões de foco que já
existem; conferir uma sugestão não aplicada seria trabalho sem tela.

Quando o detector não acha, nada é gravado. Escrever 0.5 ali seria indistinguível
de uma decisão, e o operador concluiria que o detector "achou que era no meio".
"""

from __future__ import annotations

import logging

from app.database import AsyncSessionLocal
from app.domain.short.enquadramento_rosto import (
    QUADROS_AMOSTRADOS,
    Enquadramento,
    decidir,
    momentos_do_trecho,
)
from app.infrastructure.detector_rosto import DeteccaoIndisponivel, detectar_nos_instantes
from app.models import Corte, Short
from app.services.shorts_do_bruto import por_que_nao_ha_janela

logger = logging.getLogger(__name__)


async def enquadrar_pelo_rosto(short_id: str) -> dict:
    """Detecta o rosto no trecho e grava o foco horizontal.

    Levanta `LookupError` (short/corte inexistente) e `ValueError` (sem bruto em
    disco, ou janela inválida). `DeteccaoIndisponivel` sobe como está — é falha
    de ambiente, não do trecho, e merece uma mensagem diferente na tela.
    """
    from app.services.render.render_short import _bruto_em_disco
    from app.services.shorts import _serializar

    async with AsyncSessionLocal() as db:
        short = await db.get(Short, short_id)
        if not short:
            raise LookupError(f"Short {short_id!r} nao encontrado")
        corte = await db.get(Corte, short.corte_id)
        if not corte:
            raise LookupError(f"Corte {short.corte_id!r} nao encontrado")

        inicio, fim = float(short.inicio_seg), float(short.fim_seg)
        if fim <= inicio:
            raise ValueError(por_que_nao_ha_janela(short))
        # Lido DENTRO da sessao: o `short` nao sobrevive a ela, e ler o atributo
        # depois do `async with` dispararia um lazy load numa sessao fechada.
        segmentos_json = short.segmentos

        bruto = _bruto_em_disco(corte)
        if bruto is None:
            raise ValueError(
                "O bruto deste corte nao esta mais em disco — sem ele nao da para olhar o rosto."
            )

    quadros = await detectar_nos_instantes(bruto, momentos_do_trecho(segmentos_json, inicio, fim))
    veredito = decidir(quadros)

    if veredito.achou:
        async with AsyncSessionLocal() as db:
            short = await db.get(Short, short_id)
            short.foco_x = round(float(veredito.foco_x), 3)
            await db.commit()
            serializado = _serializar(short)
    else:
        async with AsyncSessionLocal() as db:
            serializado = _serializar(await db.get(Short, short_id))

    logger.info(
        "[Rosto] short=%s foco=%s (%s)",
        short_id[:8],
        veredito.foco_x,
        veredito.motivo,
    )
    return {"short": serializado, **_descrever(veredito)}


def _descrever(veredito: Enquadramento) -> dict:
    """O veredito em forma de resposta, com o AVISO junto quando cabe.

    `pessoa_se_move` não impede o enquadramento — um ponto fixo ainda é melhor
    que o centro. Mas cala-lo faria o operador culpar o detector por um vídeo em
    que a pessoa realmente andou de um lado para o outro.
    """
    return {
        "achou": veredito.achou,
        "foco_x": veredito.foco_x,
        "motivo": veredito.motivo,
        "quadros_analisados": veredito.quadros_analisados,
        "quadros_com_rosto": veredito.quadros_com_rosto,
        "aviso": (
            "A pessoa se move bastante neste trecho — um foco fixo é um meio-termo."
            if veredito.pessoa_se_move
            else ""
        ),
    }


__all__ = ["DeteccaoIndisponivel", "QUADROS_AMOSTRADOS", "enquadrar_pelo_rosto"]
