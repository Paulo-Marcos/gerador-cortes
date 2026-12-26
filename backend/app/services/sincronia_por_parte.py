"""As partes do corte com sincronia própria (RN-64): o que a tela lê.

A regra mora em `domain/corte/sincronia_por_parte`; quem aplica no vídeo é
`sincronia_do_bruto`. Aqui a medida automática da live (RN-56) vira a lista que o
operador vê: onde a câmera ou a tela saiu de sincronia e o que o bruto faz a respeito.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.core.channel_paths import resolver_do_projeto
from app.database import AsyncSessionLocal
from app.domain.compartilhado.erros import NaoEncontrado
from app.domain.corte.segment_calculator import mesclar_desvios_sobrepostos
from app.domain.projeto.sincronia_da_live import ler_atraso_da_live_inteira, ler_degraus
from app.infrastructure import trechos_do_bruto
from app.models import Corte, Projeto
from app.services.export import (
    _desvios_do_corte,
    _intervalo_dentro_do_video,
    _segmentos_do_bruto,
)
from app.services.sincronia_da_live import VERSAO
from app.services.sincronia_do_bruto import listar_atrasos_da_webcam, obter_recortes_das_camadas

_CANVAS = (1920, 1080)


async def obter_sincronia_do_corte(corte_id: str) -> dict[str, Any]:
    """O que a medida da live achou dentro do corte, e onde ficam a câmera e a tela.

    Só lê: não mede nada. A live sem medida em dia é medida antes do próximo bruto.
    """
    async with AsyncSessionLocal() as db:
        corte = await db.get(Corte, corte_id)
        projeto = await db.get(Projeto, corte.projeto_id) if corte else None
        if corte is None or projeto is None:
            raise NaoEncontrado("Corte não encontrado")
        medida = _ler_medida(projeto)
        return {
            "medida": _descrever_medida(medida),
            "caixas": {
                nome: _em_fracoes(recorte)
                for nome, recorte in obter_recortes_das_camadas(corte, projeto).items()
            },
            "automaticas": _listar_automaticas(corte, projeto, medida) if medida else [],
            "webcam_atrasada": _listar_webcam_atrasada(corte, projeto, medida),
        }


def _listar_webcam_atrasada(
    corte: Corte, projeto: Projeto, medida: dict[str, Any] | None
) -> list[dict[str, Any]]:
    """Onde o corte vem de uma live com a webcam atrasada do começo ao fim (RN-56).

    No vídeo montado, uma por passagem: cada live tem o seu atraso.
    """
    inicio, fim = _intervalo_dentro_do_video(corte, projeto)
    if projeto.video_montado:
        atrasadas = projeto.video_montado.webcam_atrasada
    else:
        atraso_ms = ler_atraso_da_live_inteira(medida["camadas"]["webcam"]) if medida else 0
        atrasadas = [(inicio, fim, atraso_ms)] if atraso_ms else []
    return [
        {"inicio_seg": max(de, inicio), "fim_seg": min(ate, fim), "atraso_ms": atraso_ms}
        for de, ate, atraso_ms in atrasadas
        if de < fim and ate > inicio
    ]


def _ler_medida(projeto: Projeto) -> dict[str, Any] | None:
    try:
        medida = json.loads(projeto.sincronia_da_live or "null")
    except ValueError:
        return None
    return medida if medida and medida.get("versao") == VERSAO else None


def _descrever_medida(medida: dict[str, Any] | None) -> str:
    if medida is None:
        return "sem_medida"
    return "medida" if medida["camadas"]["webcam"]["conclusiva"] else "sem_sinal"


def _em_fracoes(recorte: dict[str, Any]) -> dict[str, float]:
    largura, altura = _CANVAS
    return {
        "x": recorte["x"] / largura,
        "y": recorte["y"] / altura,
        "w": recorte["w"] / largura,
        "h": recorte["h"] / altura,
    }


def _listar_automaticas(
    corte: Corte, projeto: Projeto, medida: dict[str, Any]
) -> list[dict[str, Any]]:
    inicio, fim = _intervalo_dentro_do_video(corte, projeto)
    desvios = mesclar_desvios_sobrepostos(_desvios_do_corte(corte, corte.id))
    segmentos = _segmentos_do_bruto(corte, inicio, fim, desvios)
    atrasos = listar_atrasos_da_webcam(medida, segmentos)
    no_bruto = _ler_webcam_do_bruto(corte)
    achadas = []
    for camada, medido in medida["camadas"].items():
        if not medido["conclusiva"]:
            continue
        for degrau in ler_degraus(medido["degraus"]):
            de, ate = max(degrau.inicio_seg, inicio), min(degrau.fim_seg, fim)
            if ate <= de:
                continue
            corrigidos = [
                segmento
                for segmento, atraso in zip(segmentos, atrasos, strict=True)
                if camada == "webcam"
                and atraso
                and degrau.inicio_seg <= sum(segmento) / 2 < degrau.fim_seg
            ]
            achadas.append(
                {
                    "camada": camada,
                    "inicio_seg": de,
                    "fim_seg": ate,
                    "atraso_ms": degrau.atraso_ms,
                    "trechos": [{"inicio_seg": i, "fim_seg": f} for i, f in corrigidos],
                    "no_bruto": camada == "webcam" and _cruza(no_bruto, de, ate),
                }
            )
    return sorted(achadas, key=lambda a: (a["inicio_seg"], a["camada"]))


def _ler_webcam_do_bruto(corte: Corte) -> list[list[float]]:
    """Os pedaços que o bruto no disco já traz corrigidos; vazio sem bruto ou sem registro."""
    if not corte.arquivo_clip_path:
        return []
    bruto = Path(resolver_do_projeto(corte.arquivo_clip_path, corte.projeto_id))
    aplicada = trechos_do_bruto.ler_sincronia(bruto) if bruto.is_file() else None
    return aplicada.webcam if aplicada else []


def _cruza(pedacos: list[list[float]], inicio: float, fim: float) -> bool:
    return any(a < fim and b > inicio for a, b in pedacos)
