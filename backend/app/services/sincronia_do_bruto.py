"""Prepara a correção da webcam atrasada para o bruto do corte (D-1330, RN-56).

O computador do streamer fica lento e a câmera passa a chegar atrasada em relação à
voz, enquanto a tela segue certa. A medida é da live (`sincronia_da_live`); aqui ela
vira um atraso por trecho do corte, que o bruto usa ao cortar cada part. Render, grade
e shorts partem do bruto e herdam a correção.

Decidido em 22/12/2026: o sistema aplica sozinho. Só a WEBCAM: o degrau
medido na tela pode ser da própria entrevista exibida, e quem decide sobre ele é o
operador (D-1331).

A parte que o operador ajustou à mão (RN-64) vence a automática no intervalo dela e vale
também com o ajuste do corte inteiro, que desliga só a automática.
"""

from __future__ import annotations

from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

from app.core.logging import operational_error, operational_info
from app.domain.corte.sincronia_por_parte import (
    Alvo,
    ParteDaSincronia,
    ler_partes,
    planejar_trecho,
    recortar_nos_trechos,
    recortar_partes,
)
from app.domain.corte.youtube_layout import resolver_layout_em_cascata
from app.domain.projeto.sincronia_da_live import (
    converter_caixa_em_pixels,
    ler_degraus,
    obter_atraso_no_instante,
)
from app.infrastructure import trechos_do_bruto
from app.infrastructure.ffmpeg_runner import probe_resolucao
from app.infrastructure.render.bruto_pipeline import RemendoDaWebcam
from app.infrastructure.render.imagem_adiantada import Caixa, ImagemAdiantada
from app.infrastructure.trechos_do_bruto import SincroniaAplicada
from app.models import Corte, Projeto
from app.services.app_settings import AppSettingsService
from app.services.bruto_progress import BrutoProgress
from app.services.sincronia_da_live import obter_medida_em_dia


async def preparar_remendo_da_webcam(
    corte: Corte, projeto: Projeto, video: Path, segmentos: list[tuple[float, float]]
) -> RemendoDaWebcam | None:
    """O remendo do corte, ou `None` quando não há o que corrigir.

    Falhar aqui não derruba o bruto: ele sai como sairia antes, e o motivo vai para o log.
    """
    # O operador sincronizou este corte de ouvido, movendo a voz. O editor toca a live
    # ORIGINAL, sem esta correção, então o número dele já traz o atraso inteiro da câmera,
    # mesmo quando veio depois de um bruto corrigido. Somar os dois corrigiria em dobro.
    # A parte ajustada à mão (RN-64) já desconta o ajuste do corte inteiro.
    partes = ler_partes_do_corte(corte)
    if (int(corte.audio_offset_ms or 0) != 0 and not partes) or not video.is_file():
        return None
    medicao = "concluido"
    try:
        return await _montar(corte, projeto, video, segmentos, partes)
    except Exception as exc:  # noqa: BLE001 — etapa não-fatal: não derruba o bruto
        medicao = "erro"
        operational_error("SINCRONIA", f"corte {corte.id[:8]} sem correção da webcam: {exc}")
        return None
    finally:
        BrutoProgress.marcar(corte.id, "sincronia", medicao)
        BrutoProgress.marcar(corte.id, "render", "rodando")


def ler_partes_do_corte(corte: Corte) -> list[ParteDaSincronia]:
    return ler_partes(getattr(corte, "sincronia_por_parte", None))


async def _montar(
    corte: Corte,
    projeto: Projeto,
    video: Path,
    segmentos: list[tuple[float, float]],
    partes: list[ParteDaSincronia],
) -> RemendoDaWebcam | None:
    ajuste_inteiro_ms = int(corte.audio_offset_ms or 0)
    atrasos = (0,) * len(segmentos)
    if ajuste_inteiro_ms == 0:
        atrasos = await _obter_atrasos_medidos(corte, video, segmentos, tolerar=bool(partes))
    if not any(atrasos) and not partes:
        return None
    resolucao = await probe_resolucao(video)
    if not resolucao:
        return None
    # O atraso é da câmera; o lugar dela é o que o layout deste corte disser.
    recortes = obter_recortes_das_camadas(corte, projeto)
    caixas: dict[Alvo, Caixa | None] = {
        "webcam": converter_caixa_em_pixels(recortes["webcam"], *resolucao),
        "tela": converter_caixa_em_pixels(recortes["tela"], *resolucao),
        "imagem": None,
    }
    remendo = RemendoDaWebcam(
        converter_caixa_em_pixels(recortes["webcam"], *resolucao),
        atrasos,
        _compor_por_parte(segmentos, atrasos, partes, ajuste_inteiro_ms, caixas),
    )
    if partes:
        operational_info(
            "SINCRONIA", f"corte {corte.id[:8]}: {len(partes)} parte(s) ajustada(s) à mão"
        )
    corrigidos = [a for a in atrasos if a]
    if corrigidos:
        operational_info(
            "SINCRONIA",
            f"corte {corte.id[:8]}: webcam corrigida em {len(corrigidos)} de {len(atrasos)} "
            f"trechos ({min(corrigidos):+d} a {max(corrigidos):+d} ms)",
        )
    return remendo


async def _obter_atrasos_medidos(
    corte: Corte, video: Path, segmentos: list[tuple[float, float]], *, tolerar: bool
) -> tuple[int, ...]:
    """O atraso da webcam em cada trecho. `tolerar`: a medição que falha não leva junto
    a parte que o operador ajustou à mão."""
    nenhum = (0,) * len(segmentos)
    try:
        medida = await obter_medida_em_dia(
            corte.projeto_id,
            video,
            ao_medir=lambda: BrutoProgress.comecar_a_medir_sincronia(corte.id),
        )
    except Exception as exc:  # noqa: BLE001 — sem parte à mão, quem trata é o chamador
        if not tolerar:
            raise
        operational_error("SINCRONIA", f"corte {corte.id[:8]} só com o ajuste à mão: {exc}")
        return nenhum
    if medida is None:
        return nenhum
    return listar_atrasos_da_webcam(medida, segmentos)


def listar_atrasos_da_webcam(
    medida: dict[str, Any], segmentos: list[tuple[float, float]]
) -> tuple[int, ...]:
    webcam = medida["camadas"]["webcam"]
    degraus = ler_degraus(webcam["degraus"]) if webcam["conclusiva"] else []
    # O meio do trecho decide: a part inteira anda junto.
    atrasos = (obter_atraso_no_instante(degraus, (ini + fim) / 2) for ini, fim in segmentos)
    # Webcam adiantada no zero da live: não há imagem de antes, e o trecho sai como está.
    # Decidido aqui para o registro do bruto e a tela não o contarem como corrigido.
    return tuple(
        atraso if ini + atraso / 1000 >= 0 else 0
        for (ini, _), atraso in zip(segmentos, atrasos, strict=True)
    )


def obter_recortes_das_camadas(corte: Corte, projeto: Projeto) -> dict[str, dict[str, Any]]:
    """Os retângulos da webcam e da tela no layout deste corte (canvas de 1920x1080)."""
    layout = resolver_layout_em_cascata(
        corte.layout_youtube,
        projeto.layout_youtube_padrao,
        AppSettingsService.get().youtube_layout_padrao_global,
    )
    compartilhada = layout["compartilhada"]
    return {"webcam": compartilhada["crop_facecam"], "tela": compartilhada["crop_tela"]}


def _compor_por_parte(
    segmentos: list[tuple[float, float]],
    atrasos: tuple[int, ...],
    partes: list[ParteDaSincronia],
    ajuste_inteiro_ms: int,
    caixas: dict[Alvo, Caixa | None],
) -> tuple[tuple[ImagemAdiantada, ...] | None, ...]:
    """O que colar em cada trecho tocado por uma parte; vazio no corte sem parte nenhuma."""
    if not partes:
        return ()

    def compor(segmento: tuple[float, float], atraso: int) -> tuple[ImagemAdiantada, ...] | None:
        if not recortar_partes(partes, *segmento):
            return None
        pedacos = planejar_trecho(
            segmento, partes, atraso_automatico_ms=atraso, ajuste_inteiro_ms=ajuste_inteiro_ms
        )
        return tuple(
            ImagemAdiantada(p.inicio_seg, p.fim_seg, p.atraso_ms, caixas[p.alvo]) for p in pedacos
        )

    return tuple(compor(s, a) for s, a in zip(segmentos, atrasos, strict=True))


def registrar_o_bruto(
    corte: Corte,
    bruto: Path,
    segmentos: list[tuple[float, float]],
    remendo: RemendoDaWebcam | None,
    editados: list[tuple[float, float]] | None = None,
) -> None:
    """Grava ao lado do bruto os trechos e a sincronia com que ele saiu (D-1024, RN-64)."""
    # No tempo da edição, como as partes do corte: é com elas que ele se compara depois.
    aplicado = _descrever_o_aplicado(corte, remendo, editados or segmentos)
    trechos_do_bruto.gravar(bruto, segmentos, int(corte.audio_offset_ms or 0), aplicado, editados)


def _descrever_o_aplicado(
    corte: Corte, remendo: RemendoDaWebcam | None, segmentos: list[tuple[float, float]]
) -> SincroniaAplicada:
    """O que o registro do bruto guarda. Sem remendo, nada foi aplicado: se o corte tem
    partes e a correção falhou, o bruto aparece para refazer."""
    if remendo is None:
        return SincroniaAplicada([], [])
    partes = ler_partes_do_corte(corte)
    return SincroniaAplicada(
        [asdict(p) for p in recortar_nos_trechos(partes, segmentos)],
        listar_onde_a_automatica_vale(segmentos, remendo.atrasos_ms, partes),
    )


def listar_onde_a_automatica_vale(
    segmentos: list[tuple[float, float]],
    atrasos: tuple[int, ...],
    partes: list[ParteDaSincronia],
) -> list[list[float]]:
    """Os pedaços dos trechos em que a correção automática da webcam entra."""
    desligadas = [replace(p, atraso_ms=0) for p in partes]
    return [
        [p.inicio_seg, p.fim_seg]
        for segmento, atraso in zip(segmentos, atrasos, strict=True)
        for p in planejar_trecho(
            segmento, desligadas, atraso_automatico_ms=atraso, ajuste_inteiro_ms=0
        )
    ]
