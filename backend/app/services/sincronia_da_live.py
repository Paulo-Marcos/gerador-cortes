"""Mede a deriva de sincronia de cada camada da live (D-1323).

Roda sozinho depois do download, em segundo plano. Para cada camada do layout
(a webcam `crop_facecam` e a tela `crop_tela`), mede uma janela de 20 s por
minuto de live e grava em `Projeto.sincronia_da_live` os degraus em que a
imagem daquela camada se afasta da voz. O que fazer com eles (corrigir o
bruto) fica para quem gera o bruto.

O Paulo decidiu em 22/12/2026 que o sistema aplica sozinho, sem pedir
confirmação: por isso a medição não espera ninguém e o portão de confiança
mora no domínio.
"""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.core.channel_paths import resolver_do_projeto
from app.core.logging import operational_info
from app.database import AsyncSessionLocal
from app.domain.corte.youtube_layout import resolver_layout_em_cascata
from app.domain.projeto.sincronia_da_live import (
    JanelaMedida,
    achar_degraus,
    converter_caixa_em_pixels,
    converter_degraus_em_json,
    deu_para_medir,
    listar_instantes_das_janelas,
)
from app.infrastructure.ffmpeg_runner import probe_duracao, probe_resolucao
from app.infrastructure.sincronia_da_boca import medir_janela
from app.models import Projeto
from app.services.app_settings import AppSettingsService
from app.services.tasks import fire_and_forget

# camada -> chave do retângulo no bloco `compartilhada` do layout
_CAMADAS = {"webcam": "crop_facecam", "tela": "crop_tela"}
# Três ffmpeg de cada vez: a medição divide a máquina com a transcrição que
# começa logo depois do download.
_JANELAS_EM_PARALELO = 3
VERSAO = 1


def agendar_medicao_da_sincronia(projeto_id: str, video_path: str | Path) -> None:
    """Com o vídeo no disco, mede em segundo plano: a ingestão não espera por isso
    e a transcrição começa junto. A live rebaixada que já foi medida não mede de novo."""
    if not Path(video_path).is_file():
        return
    fire_and_forget(
        medir_sincronia_da_live(projeto_id, Path(video_path)), name=f"sincronia-{projeto_id[:8]}"
    )


async def medir_sincronia_da_live(
    projeto_id: str, video: Path | None = None, *, refazer: bool = False
) -> dict | None:
    """Mede e grava a sincronia da live. Devolve o que gravou, ou `None` sem vídeo.

    A ingestão passa o `video` que acabou de baixar, porque só grava o caminho dele
    no projeto depois da legenda. Sem ele, vale o caminho gravado.

    Já medida e sem `refazer`: devolve a medida guardada, sem medir de novo.
    """
    async with AsyncSessionLocal() as db:
        projeto = await db.get(Projeto, projeto_id)
        if projeto is None:
            return None
        if projeto.sincronia_da_live and not refazer:
            return json.loads(projeto.sincronia_da_live)
        video = video or _video_da_live(projeto)
        layout = resolver_layout_em_cascata(
            None,
            projeto.layout_youtube_padrao,
            _layout_global(),
        )
    if video is None:
        return None

    medida = await _medir(video, layout)
    if medida is None:
        return None

    async with AsyncSessionLocal() as db:
        projeto = await db.get(Projeto, projeto_id)
        if projeto is None:
            return None
        projeto.sincronia_da_live = json.dumps(medida, ensure_ascii=False)
        await db.commit()
    operational_info("SINCRONIA", f"live {projeto_id[:8]}: {_resumo(medida)}")
    return medida


def _layout_global() -> Any:
    return AppSettingsService.get().youtube_layout_padrao_global


def _video_da_live(projeto: Projeto) -> Path | None:
    if not projeto.arquivo_video_path:
        return None
    caminho = resolver_do_projeto(projeto.arquivo_video_path, projeto.id)
    return caminho if caminho.is_file() else None


async def _medir(video: Path, layout: dict[str, Any]) -> dict | None:
    resolucao = await probe_resolucao(video)
    duracao = await probe_duracao(video)
    if not resolucao or not duracao:
        return None
    instantes = listar_instantes_das_janelas(duracao)
    camadas = {}
    for nome, chave in _CAMADAS.items():
        caixa = converter_caixa_em_pixels(layout["compartilhada"][chave], *resolucao)
        janelas = await _medir_camada(video, instantes, caixa)
        camadas[nome] = {
            "caixa": list(caixa),
            "janelas_medidas": len(instantes),
            "janelas_com_rosto": len(janelas),
            "conclusiva": deu_para_medir(janelas),
            "degraus": converter_degraus_em_json(achar_degraus(janelas)),
        }
    return {"versao": VERSAO, "medida_em": datetime.now(UTC).isoformat(), "camadas": camadas}


async def _medir_camada(video: Path, instantes: list[float], caixa) -> list[JanelaMedida]:
    vaga = asyncio.Semaphore(_JANELAS_EM_PARALELO)

    async def uma(instante: float) -> JanelaMedida | None:
        async with vaga:
            curva = await asyncio.to_thread(medir_janela, video, instante, caixa)
        return JanelaMedida(instante, curva) if curva else None

    medidas = await asyncio.gather(*(uma(t) for t in instantes))
    return [m for m in medidas if m is not None]


def _resumo(medida: dict) -> str:
    partes = []
    for nome, camada in medida["camadas"].items():
        degraus = camada["degraus"]
        texto = ", ".join(
            f"{d['atraso_ms']:+d} ms de {d['inicio_seg']:.0f}s a {d['fim_seg']:.0f}s"
            for d in degraus
        )
        sem_degrau = "sincronizada" if camada["conclusiva"] else "sem sinal para medir"
        partes.append(
            f"{nome} {camada['janelas_com_rosto']}/{camada['janelas_medidas']}: "
            f"{texto or sem_degrau}"
        )
    return "; ".join(partes)
