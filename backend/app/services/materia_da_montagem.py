"""De onde sai cada passagem do vídeo montado: a imagem, a medida da webcam e a fala (RN-69).

As lives de origem só são lidas: nem a medida que faltar é gravada nelas.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from app.core.logging import operational_error
from app.database import AsyncSessionLocal
from app.domain.compartilhado.erros import PedidoInvalido
from app.domain.compartilhado.time_convert import seg_to_hms_short
from app.domain.compartilhado.url_do_youtube import id_do_video
from app.domain.passagem.montagem import ItemDaMontagem
from app.domain.passagem.video_montado import VideoMontado, duracao_no_video
from app.domain.projeto.legenda_com_fala import tem_fala
from app.domain.projeto.retomada_da_live import tem_transcricao_com_fala
from app.domain.projeto.transcricao_utils import TranscricaoIndisponivelError
from app.domain.projeto.trecho_da_live import recortar_medida, recortar_transcricao
from app.infrastructure import emenda_das_passagens, video_da_passagem
from app.infrastructure.ffmpeg_runner import probe_duracao
from app.infrastructure.render.imagem_adiantada import ImagemAdiantada
from app.models import Projeto
from app.services import sincronia_da_live
from app.services.progresso_do_projeto import CanalDeProgresso
from app.services.projeto import ProjetoService
from app.services.transcricao_local import transcrever_no_lugar_da_legenda
from app.services.videos_das_passagens import pedaco_de
from sqlalchemy import select

# No fim da live, o som e a imagem não acabam juntos, e a passagem pode ir até lá.
_FOLGA_NO_FIM_SEG = 2.0


@dataclass(frozen=True)
class LiveNoApp:
    projeto_id: str
    # `None` quando a live já foi limpa.
    video: Path | None


async def lives_no_app(itens: Sequence[ItemDaMontagem]) -> dict[str, LiveNoApp]:
    """As lives destas passagens que ainda são projeto, pelo id do vídeo."""
    procuradas = {i.video_id for i in itens}
    achadas: dict[str, LiveNoApp] = {}
    async with AsyncSessionLocal() as db:
        projetos = (await db.execute(select(Projeto.id, Projeto.youtube_url))).all()
        for projeto_id, url in projetos:
            try:
                video_id = id_do_video(url)
            except PedidoInvalido:
                continue  # sem o id do vídeo, nada pôde ser guardado desta live
            if video_id not in procuradas:
                continue
            video = await ProjetoService.obter_video_proxy_path(projeto_id, db)
            if video_id not in achadas or (video and achadas[video_id].video is None):
                achadas[video_id] = LiveNoApp(projeto_id, video)
    return achadas


async def achar_videos(itens: Sequence[ItemDaMontagem], lives: dict[str, LiveNoApp]) -> list[Path]:
    """De que arquivo sai cada passagem, ou `PedidoInvalido` dizendo as que não têm nenhum."""
    videos, sem_video = [], []
    duracoes = {v: await probe_duracao(live.video) for v, live in lives.items() if live.video}
    for item in itens:
        live, arquivo = lives.get(item.video_id), pedaco_de(item).arquivo
        ate_onde = (duracoes.get(item.video_id) or 0) + _FOLGA_NO_FIM_SEG
        if live and live.video and item.fim_seg <= ate_onde:
            videos.append(live.video)
        elif await video_da_passagem.esta_inteira(arquivo, item.inicio_seg, item.fim_seg):
            videos.append(arquivo)
        else:
            sem_video.append(descrever(item))
    if sem_video:
        raise PedidoInvalido(
            f"Falta no disco o vídeo de: {'; '.join(sem_video)}. "
            "Baixe a live de novo, ou tire a passagem do roteiro."
        )
    return videos


def descrever(item: ItemDaMontagem) -> str:
    tempos = f"{seg_to_hms_short(item.inicio_seg)} → {seg_to_hms_short(item.fim_seg)}"
    return f"{tempos} de {item.titulo_da_live or item.url_da_live}"


async def medir_a_webcam(
    itens: Sequence[ItemDaMontagem], lives: dict[str, LiveNoApp]
) -> list[dict | None]:
    """O atraso da webcam em cada passagem (RN-56); `None` quando não dá para saber.

    Da live que saiu do app, vale o que ficou com a passagem.
    """
    medidas = {video_id: await _medida_da_live(live) for video_id, live in lives.items()}
    return [
        recortar_medida(medidas.get(i.video_id), i.inicio_seg, i.fim_seg) or i.sincronia
        for i in itens
    ]


async def _medida_da_live(live: LiveNoApp) -> dict | None:
    try:
        return await sincronia_da_live.obter_medida_sem_gravar(live.projeto_id, live.video)
    except Exception as exc:  # noqa: BLE001 — como no bruto: sem a medida, sai sem corrigir
        operational_error("MONTAGEM", f"live {live.projeto_id[:8]} sem medida da webcam: {exc}")
        return None


def pedacos_da_emenda(
    itens: Sequence[ItemDaMontagem], videos: Sequence[Path], medidas: Sequence[dict | None]
) -> list[emenda_das_passagens.Pedaco]:
    return [
        emenda_das_passagens.Pedaco(
            video,
            item.inicio_seg,
            duracao_no_video(item.inicio_seg, item.fim_seg),
            tuple(
                ImagemAdiantada(d["inicio_seg"], d["fim_seg"], d["atraso_ms"], caixa)
                for d in medida["degraus"]
                if d["atraso_ms"]
            )
            if medida and (caixa := tuple(medida["caixa"]))
            else (),
        )
        for item, video, medida in zip(itens, videos, medidas, strict=True)
    ]


async def obter_legenda(
    montado: VideoMontado, lives: dict[str, LiveNoApp], video: Path, canal: CanalDeProgresso
) -> list[dict]:
    """A fala do vídeo: a das lives, no tempo novo, ou transcrita aqui se faltar alguma."""
    das_lives = {v: await _transcricao(live.projeto_id) for v, live in lives.items()}
    if all(das_lives.get(i.video_id) for i in montado.itens):
        legenda = [
            linha
            for item, comeco in zip(montado.itens, montado.inicios, strict=True)
            for linha in recortar_transcricao(
                das_lives[item.video_id], item.inicio_seg, item.fim_seg, comeca_em=comeco
            )
        ]
        if tem_fala(legenda):
            return legenda
    motivo = TranscricaoIndisponivelError("Falta a legenda de uma das lives deste vídeo.")
    return await transcrever_no_lugar_da_legenda(str(video), motivo, canal)


async def _transcricao(projeto_id: str) -> list[dict]:
    async with AsyncSessionLocal() as db:
        crua = await db.scalar(select(Projeto.transcricao_raw).where(Projeto.id == projeto_id))
    return json.loads(crua) if crua and tem_transcricao_com_fala(crua) else []


async def layout_em_comum(lives: dict[str, LiveNoApp]) -> str:
    """O layout das lives, se todas usam o mesmo; senão, o vídeo segue o do canal."""
    async with AsyncSessionLocal() as db:
        layouts = set(
            await db.scalars(
                select(Projeto.layout_youtube_padrao).where(
                    Projeto.id.in_([live.projeto_id for live in lives.values()])
                )
            )
        )
    return layouts.pop() if len(layouts) == 1 else "{}"
