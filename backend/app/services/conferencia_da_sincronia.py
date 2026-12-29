"""Confere no vídeo pronto do short se a imagem andou o que o ajuste pediu (RN-88).

Roda depois do render, em segundo plano: não segura nem derruba nada. Diz se o APP aplicou o
ajuste, comparando o short com o bruto; não diz se a boca ficou perfeita, porque num trecho
de segundos a boca não dá medida.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

from app.core.channel_paths import resolver_do_projeto
from app.database import AsyncSessionLocal
from app.domain.projeto.sincronia_da_live import converter_caixa_em_pixels
from app.infrastructure.conferencia_da_imagem import medir_deslocamento
from app.infrastructure.ffmpeg_runner import probe_resolucao
from app.models import Corte, Projeto, Short
from app.services.fala_do_bruto import bruto_em_disco
from app.services.shorts_do_bruto import janelas_de
from app.services.sincronia_do_bruto import obter_recortes_das_camadas
from app.services.sincronia_do_short import ler_do_video
from app.services.tasks import fire_and_forget

_CONFERIR_SEG = 12.0
_CONFERIR_MINIMO_SEG = 5.0
# Um quadro e meio: o arredondamento dos quadros do bruto e do short.
_TOLERANCIA_MS = 50


def conferir_a_sincronia(short_id: str) -> None:
    fire_and_forget(conferir(short_id), name=f"sincronia-short-{short_id[:8]}")


async def conferir(short_id: str) -> None:
    async with AsyncSessionLocal() as db:
        short = await db.get(Short, short_id)
        ajuste = ler_do_video(short) if short else None
        if short is None or not ajuste or not ajuste["pedacos"]:
            return
        corte = await db.get_one(Corte, short.corte_id)
        projeto = await db.get_one(Projeto, corte.projeto_id)
        saiu_assim, arquivo = short.sincronia_do_video, short.arquivo_short_path
    ajuste["conferencia"] = await _comparar(short, corte, projeto, ajuste["pedacos"])
    async with AsyncSessionLocal() as db, db.begin():
        agora = await db.get(Short, short_id)
        # Renderizado de novo enquanto se media: esta conferência é do vídeo anterior.
        if agora and (agora.sincronia_do_video, agora.arquivo_short_path) == (saiu_assim, arquivo):
            agora.sincronia_do_video = json.dumps(ajuste)


async def _comparar(
    short: Short, corte: Corte, projeto: Projeto, pedacos: list[list[float]]
) -> dict[str, Any]:
    nada: dict[str, Any] = {"situacao": "nao_deu", "sobra_ms": 0}
    bruto = bruto_em_disco(corte.arquivo_clip_path, corte.projeto_id)
    video = resolver_do_projeto(short.arquivo_short_path, corte.projeto_id)
    resolucao = await probe_resolucao(bruto) if bruto else None
    lugar = _achar_o_que_comparar(janelas_de(short), pedacos)
    if bruto is None or resolucao is None or lugar is None or not video.is_file():
        return nada
    no_bruto, no_short, dura, atraso_ms = lugar
    webcam = converter_caixa_em_pixels(
        obter_recortes_das_camadas(corte, projeto)["webcam"], *resolucao
    )
    andou_ms = await asyncio.to_thread(
        medir_deslocamento,
        bruto,
        video,
        no_bruto=no_bruto,
        no_short=no_short,
        dura=dura,
        webcam=webcam,
    )
    if andou_ms is None:
        return nada
    # Mostrar o quadro de `t + atraso` é a imagem vir `atraso` antes: a soma tem de dar zero.
    sobra_ms = andou_ms + atraso_ms
    situacao = "aplicado" if abs(sobra_ms) <= _TOLERANCIA_MS else "fora"
    return {"situacao": situacao, "sobra_ms": sobra_ms}


def _achar_o_que_comparar(
    janelas: list[tuple[float, float]], pedacos: list[list[float]]
) -> tuple[float, float, float, int] | None:
    """(no bruto, no short, quanto dura, atraso) do maior pedaço contínuo já ajustado."""
    achados = []
    no_short = 0.0
    for ini, fim in janelas:
        for de, ate, ms in pedacos:
            a, b = max(ini, de), min(fim, ate)
            if b - a >= _CONFERIR_MINIMO_SEG:
                achados.append((a, no_short + a - ini, min(b - a, _CONFERIR_SEG), int(ms)))
        no_short += fim - ini
    return max(achados, key=lambda achado: achado[2], default=None)
