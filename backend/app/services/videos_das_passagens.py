"""O vídeo das passagens guardadas para temas, que fica quando a live é limpa (RN-15, RN-60)."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from app.domain.compartilhado.erros import PedidoInvalido
from app.domain.compartilhado.time_convert import seg_to_hms_short
from app.domain.compartilhado.url_do_youtube import id_do_video
from app.domain.passagem.montagem import ItemDaMontagem, itens_do_json
from app.domain.passagem.video_montado import VideoMontado
from app.infrastructure import video_da_passagem
from app.infrastructure.ffmpeg_runner import probe_duracao
from app.models import Montagem, PassagemGuardada, Projeto, StatusProjeto
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import load_only

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PedacoDaLive:
    """O que um arquivo guarda. Duas passagens iguais, em temas diferentes, são um pedaço só."""

    video_id: str
    inicio_seg: float
    fim_seg: float

    @property
    def arquivo(self) -> Path:
        return video_da_passagem.caminho(self.video_id, self.inicio_seg, self.fim_seg)


def pedaco_de(passagem: PassagemGuardada | ItemDaMontagem) -> PedacoDaLive:
    return PedacoDaLive(passagem.video_id, passagem.inicio_seg, passagem.fim_seg)


async def pedacos_da_live(projeto: Projeto, db: AsyncSession) -> set[PedacoDaLive]:
    """O que o operador guardou desta live, em qualquer tema ou montagem."""
    pedacos = await _em_uso(db)
    if not pedacos:
        return set()
    try:
        video_id = id_do_video(projeto.youtube_url)
    except PedidoInvalido:
        return set()  # sem o id do vídeo, nada pôde ser guardado desta live
    return {p for p in pedacos if p.video_id == video_id}


async def copiar(pedacos: Iterable[PedacoDaLive], original: Path) -> None:
    """Copia e confere cada pedaço, ou `PedidoInvalido` no primeiro que não der."""
    for p in sorted(pedacos, key=lambda p: p.inicio_seg):
        try:
            await video_da_passagem.copiar(original, p.arquivo, p.inicio_seg, p.fim_seg)
        except (video_da_passagem.CopiaIncompleta, RuntimeError, OSError) as erro:
            logger.exception("[Passagens] cópia de %s falhou", p.arquivo.name)
            tempos = f"{seg_to_hms_short(p.inicio_seg)} → {seg_to_hms_short(p.fim_seg)}"
            causa = (
                "O vídeo da live no disco não tem esse pedaço inteiro, com imagem e som. "
                "Para seguir mesmo assim, tire a passagem do tema e da montagem."
                if isinstance(erro, video_da_passagem.CopiaIncompleta)
                else "Confira o espaço em disco e tente de novo, ou tire a passagem do tema "
                "e da montagem."
            )
            raise PedidoInvalido(
                f"Nada foi apagado: não deu para guardar o vídeo da passagem {tempos}. {causa}"
            ) from erro


async def bytes_ocupados(pedacos: Iterable[PedacoDaLive]) -> tuple[int, int]:
    """Quantos pedaços têm vídeo guardado, e quanto eles ocupam."""
    arquivos = {p.arquivo for p in pedacos}

    def medir() -> list[int]:
        return [a.stat().st_size for a in arquivos if a.is_file()]

    tamanhos = await asyncio.to_thread(medir)
    return len(tamanhos), sum(tamanhos)


@dataclass(frozen=True)
class PrevisaoDasPassagens:
    """O que ficaria de uma live removida agora. O espaço é estimado para o que falta copiar."""

    com_video: int
    sem_video: int
    espaco_mb: float


async def prever(pedacos: set[PedacoDaLive], original: Path | None) -> PrevisaoDasPassagens:
    copiados = {p for p in pedacos if p.arquivo.is_file()}
    _, ocupados = await bytes_ocupados(copiados)
    faltam = pedacos - copiados
    if original is None or not faltam:
        return PrevisaoDasPassagens(len(copiados), len(faltam), round(ocupados / 1_000_000, 1))
    # Sem recodificar, a cópia pesa o mesmo por segundo que a live.
    duracao = await probe_duracao(original)
    por_segundo = original.stat().st_size / duracao if duracao else 0
    ocupados += por_segundo * sum(p.fim_seg - p.inicio_seg for p in faltam)
    return PrevisaoDasPassagens(len(pedacos), 0, round(ocupados / 1_000_000, 1))


async def bytes_do_canal(db: AsyncSession) -> int:
    _, ocupados = await bytes_ocupados(await _em_uso(db))
    return ocupados


async def soltar_se_ninguem_usa(pedaco: PedacoDaLive, db: AsyncSession) -> None:
    """Apaga o vídeo da passagem desfeita, a menos que outro tema ou montagem use o pedaço."""
    if pedaco in await _em_uso(db):
        return
    try:
        await asyncio.to_thread(pedaco.arquivo.unlink, missing_ok=True)
    except OSError:
        # Aberto noutro programa, no Windows. A passagem já saiu; sobra só o espaço.
        logger.warning("[Passagens] %s não saiu do disco", pedaco.arquivo.name, exc_info=True)


async def soltar_as_do_video(montagem: str, db: AsyncSession) -> None:
    """As cópias que só o vídeo montado segurava: ele ficou pronto, ou foi removido (RN-69)."""
    for pedaco in {pedaco_de(i) for i in VideoMontado.do_json(montagem).itens}:
        await soltar_se_ninguem_usa(pedaco, db)


async def _em_uso(db: AsyncSession) -> set[PedacoDaLive]:
    """Todo pedaço que não pode sair do disco: os dos temas, os das montagens (RN-66) e os
    do vídeo que ainda não ficou pronto (RN-69)."""
    so_o_pedaco = load_only(
        PassagemGuardada.video_id, PassagemGuardada.inicio_seg, PassagemGuardada.fim_seg
    )
    guardadas = await db.scalars(select(PassagemGuardada).options(so_o_pedaco))
    montagens = await db.scalars(select(Montagem.itens))
    nas_montagens = [item for itens in montagens for item in itens_do_json(itens)]
    inacabados = await db.scalars(
        select(Projeto.montagem).where(
            Projeto.montagem.is_not(None), Projeto.status != StatusProjeto.PRONTO
        )
    )
    nos_videos = [item for m in inacabados for item in VideoMontado.do_json(m or "").itens]
    return {pedaco_de(p) for p in [*guardadas, *nas_montagens, *nos_videos]}
