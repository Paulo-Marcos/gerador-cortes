"""Prepara a correção da webcam atrasada para o bruto do corte (D-1330, RN-56).

O computador do streamer fica lento e a câmera passa a chegar atrasada em relação à
voz, enquanto a tela segue certa. A medida é da live (`sincronia_da_live`); aqui ela
vira um atraso por trecho do corte, que o bruto usa ao cortar cada part. Render, grade
e shorts partem do bruto e herdam a correção.

Decidido em 22/12/2026: o sistema aplica sozinho. Só a WEBCAM: o degrau
medido na tela pode ser da própria entrevista exibida, e quem decide sobre ele é o
operador (D-1331).
"""

from __future__ import annotations

from pathlib import Path

from app.core.logging import operational_error, operational_info
from app.domain.corte.youtube_layout import resolver_layout_em_cascata
from app.domain.projeto.sincronia_da_live import (
    converter_caixa_em_pixels,
    ler_degraus,
    obter_atraso_no_instante,
)
from app.infrastructure.ffmpeg_runner import probe_resolucao
from app.infrastructure.render.bruto_pipeline import RemendoDaWebcam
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
    if int(corte.audio_offset_ms or 0) != 0 or not video.is_file():
        return None
    medicao = "concluido"
    try:
        return await _montar(corte, projeto, video, segmentos)
    except Exception as exc:  # noqa: BLE001 — etapa não-fatal: não derruba o bruto
        medicao = "erro"
        operational_error("SINCRONIA", f"corte {corte.id[:8]} sem correção da webcam: {exc}")
        return None
    finally:
        BrutoProgress.marcar(corte.id, "sincronia", medicao)
        BrutoProgress.marcar(corte.id, "render", "rodando")


async def _montar(
    corte: Corte, projeto: Projeto, video: Path, segmentos: list[tuple[float, float]]
) -> RemendoDaWebcam | None:
    medida = await obter_medida_em_dia(
        corte.projeto_id,
        video,
        ao_medir=lambda: BrutoProgress.comecar_a_medir_sincronia(corte.id),
    )
    if medida is None:
        return None
    webcam = medida["camadas"]["webcam"]
    degraus = ler_degraus(webcam["degraus"]) if webcam["conclusiva"] else []
    # O meio do trecho decide: a part inteira anda junto.
    atrasos = tuple(obter_atraso_no_instante(degraus, (ini + fim) / 2) for ini, fim in segmentos)
    if not any(atrasos):
        return None
    resolucao = await probe_resolucao(video)
    if not resolucao:
        return None
    # O atraso é da câmera; o lugar dela é o que o layout deste corte disser.
    layout = resolver_layout_em_cascata(
        corte.layout_youtube,
        projeto.layout_youtube_padrao,
        AppSettingsService.get().youtube_layout_padrao_global,
    )
    caixa = converter_caixa_em_pixels(layout["compartilhada"]["crop_facecam"], *resolucao)
    corrigidos = [a for a in atrasos if a]
    operational_info(
        "SINCRONIA",
        f"corte {corte.id[:8]}: webcam corrigida em {len(corrigidos)} de {len(atrasos)} trechos "
        f"({min(corrigidos):+d} a {max(corrigidos):+d} ms)",
    )
    return RemendoDaWebcam(caixa, atrasos)
