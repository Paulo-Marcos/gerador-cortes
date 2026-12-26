"""Que layout o vídeo montado recebe, e que passagens foram gravadas em outro (RN-69)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from app.domain.compartilhado.erros import PedidoInvalido
from app.domain.compartilhado.url_do_youtube import id_do_video
from app.domain.corte.youtube_layout import resolver_layout_em_cascata
from app.domain.passagem.montagem import ItemDaMontagem
from app.models import Projeto
from app.services.app_settings import AppSettingsService
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

_DO_CANAL = "{}"


@dataclass(frozen=True)
class LayoutDoVideo:
    layout: str
    # Ids das passagens cuja live tira a webcam ou a tela de outro lugar da imagem.
    destoam: list[str]


async def layout_do_video(db: AsyncSession, itens: Sequence[ItemDaMontagem]) -> LayoutDoVideo:
    """O das lives, se todas recortam a imagem do mesmo jeito; senão, o do canal.

    Da live que saiu do app não se sabe o layout, e ela não conta.
    """
    das_lives = await _das_lives(db, {i.video_id for i in itens})
    recortes = {video_id: _recortes(layout) for video_id, layout in das_lives.items()}
    primeiro = next(iter(das_lives), None)
    if primeiro and all(r == recortes[primeiro] for r in recortes.values()):
        return LayoutDoVideo(das_lives[primeiro], [])
    do_video = _recortes(_DO_CANAL)
    return LayoutDoVideo(
        _DO_CANAL,
        [i.passagem_id for i in itens if recortes.get(i.video_id, do_video) != do_video],
    )


async def _das_lives(db: AsyncSession, procuradas: set[str]) -> dict[str, str]:
    achadas: dict[str, str] = {}
    linhas = await db.execute(select(Projeto.youtube_url, Projeto.layout_youtube_padrao))
    for url, layout in linhas.all():
        try:
            video_id = id_do_video(url)
        except PedidoInvalido:
            continue  # sem o id do vídeo, nada pôde ser guardado desta live
        if video_id in procuradas:
            achadas.setdefault(video_id, layout)
    return achadas


def _recortes(layout: str) -> tuple[Any, ...]:
    """De onde a imagem sai. O fundo e o lugar no quadro são gosto, e servem a qualquer live."""
    efetivo = resolver_layout_em_cascata(
        None, layout, AppSettingsService.get().youtube_layout_padrao_global
    )
    dividido = efetivo["compartilhada"]
    return (
        efetivo["modo_padrao"],
        dividido["telas"],
        dividido["crop_facecam"],
        dividido["crop_tela"],
        efetivo["full"]["crop"],
    )
