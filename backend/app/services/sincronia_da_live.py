"""Mede a deriva de sincronia de cada camada da live (D-1323).

Roda sozinho depois do download, em segundo plano. Para cada camada do layout
(a webcam `crop_facecam` e a tela `crop_tela`), mede uma janela de 20 s por
minuto de live e grava em `Projeto.sincronia_da_live` os degraus em que a
imagem daquela camada se afasta da voz. Quem corrige é o bruto
(`sincronia_do_bruto`, D-1330), que mede antes a live ainda sem medida em dia.

O Paulo decidiu em 22/12/2026 que o sistema aplica sozinho, sem pedir
confirmação: por isso a medição não espera ninguém e o portão de confiança
mora no domínio.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from weakref import WeakValueDictionary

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
    falta_confirmar_o_atraso,
    listar_instantes_das_janelas,
    medir_atraso_da_live_inteira,
    medir_atraso_normal,
    passa_do_vies,
)
from app.infrastructure.ffmpeg_runner import probe_duracao, probe_resolucao
from app.infrastructure.sincronia_da_boca import Caixa, decodificar_uma_vez, medir_janela
from app.models import Projeto
from app.services.app_settings import AppSettingsService
from app.services.tasks import fire_and_forget

# camada -> chave do retângulo no bloco `compartilhada` do layout
_CAMADAS = {"webcam": "crop_facecam", "tela": "crop_tela"}
# Três ffmpeg de cada vez: a medição divide a máquina com a transcrição que
# começa logo depois do download.
_JANELAS_EM_PARALELO = 3
# 2: a borda do degrau vem das janelas, e o atraso normal da camada é gravado (D-1330).
VERSAO = 2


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
    async with _vez_da_live(projeto_id):
        live = await _ler_live(projeto_id)
        if live is None:
            return None
        if live.medida and not refazer:
            return live.medida
        video = video or live.video
        return await _medir_e_gravar(projeto_id, video, live.layout) if video else None


async def obter_medida_em_dia(
    projeto_id: str, video: Path, *, ao_medir: Callable[[], None]
) -> dict | None:
    """A medida que vale para corrigir um bruto agora (D-1330), medindo se for preciso.

    Mede de novo quando a live não tem medida (é antiga, ou o app fechou no meio),
    quando ela é de outra versão do método ou quando o retângulo da webcam mudou.
    `ao_medir` avisa que vai demorar: são minutos, uma vez por live.
    """
    vez = _vez_da_live(projeto_id)
    if vez.locked():
        ao_medir()
    async with vez:
        live = await _ler_live(projeto_id)
        if live is None:
            return None
        if live.medida and await _esta_em_dia(live.medida, live.layout, video):
            return live.medida
        ao_medir()
        return await _medir_e_gravar(projeto_id, video, live.layout)


async def obter_medida_sem_gravar(
    projeto_id: str, video: Path | None, ja_medida: list[int] | None = None
) -> dict | None:
    """A medida em dia desta live, para o vídeo montado que só a lê (RN-69).

    Medida agora se for preciso, mas nada se grava nela. `ja_medida` é o retângulo da webcam
    que quem chama já mediu: se ainda é esse, `None`, sem medir de novo. Sem o vídeo, vale a
    que houver.
    """
    async with _vez_da_live(projeto_id):
        live = await _ler_live(projeto_id)
        if live is None:
            return None
        if video is None:
            return live.medida if live.medida and live.medida.get("versao") == VERSAO else None
        if live.medida and await _esta_em_dia(live.medida, live.layout, video):
            return live.medida
        if ja_medida and ja_medida == await _caixa_da_webcam(live.layout, video):
            return None
        return await _medir(video, live.layout)


@dataclass(frozen=True)
class _Live:
    medida: dict | None
    layout: dict[str, Any]
    video: Path | None


# Uma medição por live de cada vez: os brutos em lote da mesma live, ou o bruto pedido
# com a medição do download ainda rodando, esperam por ela em vez de medir em dobro.
_vezes: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()


def _vez_da_live(projeto_id: str) -> asyncio.Lock:
    return _vezes.setdefault(projeto_id, asyncio.Lock())


async def _ler_live(projeto_id: str) -> _Live | None:
    async with AsyncSessionLocal() as db:
        projeto = await db.get(Projeto, projeto_id)
        # O vídeo montado já saiu com a webcam no lugar: corrigi-lo de novo a tiraria (RN-69).
        if projeto is None or getattr(projeto, "montagem", None) is not None:
            return None
        return _Live(
            medida=json.loads(projeto.sincronia_da_live) if projeto.sincronia_da_live else None,
            layout=obter_layout_da_live(projeto),
            video=_video_da_live(projeto),
        )


async def _esta_em_dia(medida: dict, layout: dict[str, Any], video: Path) -> bool:
    # Só a que parece atrasada é medida de novo: subir a versão refaria todas as lives.
    if medida.get("versao") != VERSAO or falta_confirmar_o_atraso(medida["camadas"]["webcam"]):
        return False
    atual = await _caixa_da_webcam(layout, video)
    return atual is None or medida["camadas"]["webcam"]["caixa"] == atual


async def webcam_da_live_mudou(projeto: Projeto, medida: dict, video: Path) -> bool:
    """Se o recorte da webcam da live não é mais o que se mediu: o próximo bruto mede de novo.

    `video` pode ser um bruto dela, que tem a mesma resolução.
    """
    atual = await _caixa_da_webcam(obter_layout_da_live(projeto), video)
    return atual is not None and medida["camadas"]["webcam"]["caixa"] != atual


async def _caixa_da_webcam(layout: dict[str, Any], video: Path) -> list[int] | None:
    resolucao = await probe_resolucao(video)
    if not resolucao:
        return None
    webcam = layout["compartilhada"][_CAMADAS["webcam"]]
    return list(converter_caixa_em_pixels(webcam, *resolucao))


async def _medir_e_gravar(projeto_id: str, video: Path, layout: dict[str, Any]) -> dict | None:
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


def obter_layout_da_live(projeto: Projeto) -> dict[str, Any]:
    """O layout com que a live é medida: o dela, senão o do canal. O de um corte não entra."""
    return resolver_layout_em_cascata(None, projeto.layout_youtube_padrao, _layout_global())


def _layout_global() -> Any:
    return AppSettingsService.get().youtube_layout_padrao_global


def ler_medida(projeto: Projeto) -> dict[str, Any] | None:
    """A medida guardada da live; `None` sem ela, ilegível ou de versão anterior."""
    try:
        medida = json.loads(projeto.sincronia_da_live or "null")
    except ValueError:
        return None
    return medida if medida and medida.get("versao") == VERSAO else None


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
    caixas = {
        nome: converter_caixa_em_pixels(layout["compartilhada"][chave], *resolucao)
        for nome, chave in _CAMADAS.items()
    }
    camadas = {}
    for nome, janelas in (await _medir_camadas(video, instantes, caixas)).items():
        camadas[nome] = {
            "caixa": list(caixas[nome]),
            "janelas_medidas": len(instantes),
            "janelas_com_rosto": len(janelas),
            "conclusiva": deu_para_medir(janelas),
            "atraso_normal_ms": medir_atraso_normal(janelas),
            "atraso_da_live_ms": medir_atraso_da_live_inteira(janelas),
            "degraus": converter_degraus_em_json(achar_degraus(janelas)),
        }
    return {"versao": VERSAO, "medida_em": datetime.now(UTC).isoformat(), "camadas": camadas}


async def _medir_camadas(
    video: Path, instantes: list[float], caixas: dict[str, Caixa]
) -> dict[str, list[JanelaMedida]]:
    """As janelas com rosto de cada camada. Cada instante é decodificado uma vez para todas."""
    vaga = asyncio.Semaphore(_JANELAS_EM_PARALELO)

    async def no_instante(instante: float) -> list[tuple[float, ...] | None]:
        async with vaga:
            return await asyncio.to_thread(_medir_instante, video, instante, list(caixas.values()))

    por_instante = await asyncio.gather(*(no_instante(t) for t in instantes))
    janelas: dict[str, list[JanelaMedida]] = {nome: [] for nome in caixas}
    for instante, curvas in zip(instantes, por_instante, strict=True):
        for nome, curva in zip(caixas, curvas, strict=True):
            if curva:
                janelas[nome].append(JanelaMedida(instante, curva))
    return janelas


def _medir_instante(
    video: Path, instante: float, caixas: list[Caixa]
) -> list[tuple[float, ...] | None]:
    with decodificar_uma_vez(video, instante, caixas):
        return [medir_janela(video, instante, caixa) for caixa in caixas]


def _resumo(medida: dict) -> str:
    partes = []
    for nome, camada in medida["camadas"].items():
        texto = ", ".join(
            f"{d['atraso_ms']:+d} ms de {d['inicio_seg']:.0f}s a {d['fim_seg']:.0f}s"
            for d in camada["degraus"]
        )
        partes.append(
            f"{nome} {camada['janelas_com_rosto']}/{camada['janelas_medidas']}: "
            f"{texto or _descrever_sem_degrau(camada)}"
        )
    return "; ".join(partes)


def _descrever_sem_degrau(camada: dict) -> str:
    if not camada["conclusiva"]:
        return "sem sinal para medir"
    if passa_do_vies(camada["atraso_normal_ms"]):
        return f"{camada['atraso_normal_ms']:+d} ms na live toda, sem trecho bom para comparar"
    return "sincronizada"
