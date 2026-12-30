"""As partes do corte com sincronia própria (RN-64): o que a tela lê.

A regra mora em `domain/corte/sincronia_por_parte`; quem aplica no vídeo é
`sincronia_do_bruto`. Aqui a medida automática da live (RN-56) vira a lista que o
operador vê: onde a câmera ou a tela saiu de sincronia e o que o bruto faz a respeito.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from itertools import chain, groupby
from pathlib import Path
from typing import Any

from app.core.channel_paths import resolver_do_projeto
from app.database import AsyncSessionLocal
from app.domain.compartilhado.erros import NaoEncontrado
from app.domain.corte.segment_calculator import mesclar_desvios_sobrepostos
from app.domain.projeto.correcao_da_webcam import PedacoDaCorrecao
from app.domain.projeto.sincronia_da_live import ler_degraus
from app.infrastructure import trechos_do_bruto
from app.infrastructure.trechos_do_bruto import SincroniaAplicada
from app.models import Corte, Projeto
from app.services.export import (
    _desvios_do_corte,
    _intervalo_dentro_do_video,
    _segmentos_do_bruto,
)
from app.services.sincronia_da_live import VERSAO
from app.services.sincronia_do_bruto import (
    ler_partes_do_corte,
    listar_correcao_da_webcam,
    listar_onde_a_automatica_vale,
    obter_recortes_das_camadas,
)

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
        automatica = _listar_correcao(corte, projeto, medida)
        return {
            "medida": _descrever_medida(medida),
            "caixas": {
                nome: _em_fracoes(recorte)
                for nome, recorte in obter_recortes_das_camadas(corte, projeto).items()
            },
            "automaticas": _listar_automaticas(corte, projeto, medida, automatica)
            if medida
            else [],
            "webcam_atrasada": _listar_webcam_atrasada(corte, projeto, medida),
            "proximo_bruto": [asdict(p) for do_trecho in automatica for p in do_trecho],
            "bruto_corrigido": _ja_saiu_corrigido(corte, automatica),
        }


def _listar_segmentos(corte: Corte, projeto: Projeto) -> list[tuple[float, float]]:
    inicio, fim = _intervalo_dentro_do_video(corte, projeto)
    desvios = mesclar_desvios_sobrepostos(_desvios_do_corte(corte, corte.id))
    return _segmentos_do_bruto(corte, inicio, fim, desvios)


def _listar_correcao(
    corte: Corte, projeto: Projeto, medida: dict[str, Any] | None
) -> tuple[tuple[PedacoDaCorrecao, ...], ...]:
    """O que o próximo bruto corrige sozinho, sem contar as partes à mão, que a tela desconta."""
    if medida is None or projeto.video_montado:
        return ()
    por_trecho = listar_correcao_da_webcam(medida, _listar_segmentos(corte, projeto))
    return tuple(tuple(p for p in do_trecho if p.atraso_ms) for do_trecho in por_trecho)


def _ja_saiu_corrigido(corte: Corte, automatica: tuple[tuple[PedacoDaCorrecao, ...], ...]) -> bool:
    """Se o bruto no disco já traz esta mesma correção: refazê-lo não mudaria a webcam."""
    aplicada = _ler_o_aplicado(corte)
    vale = listar_onde_a_automatica_vale(automatica, ler_partes_do_corte(corte))
    if aplicada is None or not vale:
        return False
    return [[p.inicio_seg, p.fim_seg] for p in vale] == aplicada.webcam and [
        p.atraso_ms for p in vale
    ] == aplicada.webcam_ms


def _listar_webcam_atrasada(
    corte: Corte, projeto: Projeto, medida: dict[str, Any] | None
) -> list[dict[str, Any]]:
    """Onde o corte vem de uma live com a webcam atrasada do começo ao fim (RN-56).

    No vídeo montado, uma por passagem: cada live tem o seu atraso, e a emenda já gravou a
    correção dos degraus. Na live, uma por correção: `ja_corrige_ms` é o que o bruto faz ali
    se o operador recusar a correção da live inteira.
    """
    inicio, fim = _intervalo_dentro_do_video(corte, projeto)
    if projeto.video_montado:
        return [
            _atrasada(max(de, inicio), min(ate, fim), atraso_ms, 0)
            for de, ate, atraso_ms in projeto.video_montado.webcam_atrasada
            if de < fim and ate > inicio
        ]
    if medida is None or not (atraso_ms := medida["camadas"]["webcam"].get("atraso_da_live_ms")):
        return []
    segmentos = sorted(_listar_segmentos(corte, projeto))
    por_trecho = listar_correcao_da_webcam(medida, segmentos, com_a_live_inteira=False)
    # Os trechos vizinhos com a mesma correção são um só: o que sai do bruto entre eles não
    # precisa de parte, e um corte aceita poucas.
    vizinhos = [
        (ja_corrige_ms, list(grupo))
        for ja_corrige_ms, grupo in groupby(chain(*por_trecho), key=lambda p: p.atraso_ms)
    ]
    return [_atrasada(g[0].inicio_seg, g[-1].fim_seg, atraso_ms, ja) for ja, g in vizinhos]


def _atrasada(inicio: float, fim: float, atraso_ms: int, ja_corrige_ms: int) -> dict[str, Any]:
    return {
        "inicio_seg": inicio,
        "fim_seg": fim,
        "atraso_ms": atraso_ms,
        "ja_corrige_ms": ja_corrige_ms,
    }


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
    corte: Corte,
    projeto: Projeto,
    medida: dict[str, Any],
    automatica: tuple[tuple[PedacoDaCorrecao, ...], ...],
) -> list[dict[str, Any]]:
    inicio, fim = _intervalo_dentro_do_video(corte, projeto)
    aplicada = _ler_o_aplicado(corte)
    achadas = []
    for camada, medido in medida["camadas"].items():
        if not medido["conclusiva"]:
            continue
        for degrau in ler_degraus(medido["degraus"]):
            de, ate = max(degrau.inicio_seg, inicio), min(degrau.fim_seg, fim)
            if ate <= de:
                continue
            corrigidos = [
                p
                for p in chain(*automatica)
                if camada == "webcam"
                and degrau.inicio_seg <= (p.inicio_seg + p.fim_seg) / 2 < degrau.fim_seg
            ]
            # Com a live inteira atrasada, o total ali: é quanto o bruto anda, e é o que a
            # parte à mão tem de repor.
            atraso_ms = corrigidos[0].atraso_ms if corrigidos else degrau.atraso_ms
            achadas.append(
                {
                    "camada": camada,
                    "inicio_seg": de,
                    "fim_seg": ate,
                    "atraso_ms": atraso_ms,
                    "trechos": [
                        {"inicio_seg": p.inicio_seg, "fim_seg": p.fim_seg} for p in corrigidos
                    ],
                    "no_bruto": camada == "webcam"
                    and atraso_ms in _listar_ms_no_bruto(aplicada, de, ate, degrau.atraso_ms),
                }
            )
    return sorted(achadas, key=lambda a: (a["inicio_seg"], a["camada"]))


def _ler_o_aplicado(corte: Corte) -> SincroniaAplicada | None:
    """O que o bruto no disco já traz corrigido; `None` sem bruto ou sem registro."""
    if not corte.arquivo_clip_path:
        return None
    bruto = Path(resolver_do_projeto(corte.arquivo_clip_path, corte.projeto_id))
    return trechos_do_bruto.ler_sincronia(bruto) if bruto.is_file() else None


def _listar_ms_no_bruto(
    aplicada: SincroniaAplicada | None, inicio: float, fim: float, degrau_ms: int
) -> list[int]:
    """Quanto o bruto do disco andou ali. O de antes não guardava os ms, e só tirava o degrau."""
    if aplicada is None:
        return []
    ms = aplicada.webcam_ms or [degrau_ms] * len(aplicada.webcam)
    return [m for (a, b), m in zip(aplicada.webcam, ms, strict=True) if a < fim and b > inicio]
