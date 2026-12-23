"""A legenda que foi queimada no `short.mp4`, guardada ao lado dele (RN-56).

A conferência precisa da legenda que está NO arquivo. Remontá-la depois daria outra: a
transcrição, as bordas e a colagem do short podem ter mudado desde o render.
"""

from __future__ import annotations

import json
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

from app.infrastructure.worker_queue import escrever_json_atomico

_PROPS_DA_CAMADA = "camada_final.props.json"


@dataclass(frozen=True)
class LegendaDoRender:
    captions: list[dict]
    # Vazio: render anterior a este registro.
    fonte: str


def assinatura(video: Path) -> str:
    """O que muda quando o arquivo é renderizado de novo; vazio se ele não existe."""
    try:
        dados = video.stat()
    except OSError:
        return ""
    return f"{dados.st_size}-{dados.st_mtime_ns}"


def gravar(video: Path, captions: list[dict], fonte: str) -> None:
    """Best-effort: o vídeo já está pronto, e sem o registro restam as props da camada."""
    with suppress(OSError):
        escrever_json_atomico(
            _arquivo(video), {"video": assinatura(video), "fonte": fonte, "captions": captions}
        )


def ler(video: Path) -> LegendaDoRender | None:
    """A legenda deste arquivo, ou `None` quando não dá para saber qual foi."""
    dados = _json(_arquivo(video))
    if dados and dados.get("video") == assinatura(video):
        return LegendaDoRender(dados["captions"], dados["fonte"])
    return _das_props_da_camada(video)


def _das_props_da_camada(video: Path) -> LegendaDoRender | None:
    """O short renderizado antes do registro: as props da camada ficaram na pasta.

    Só valem se forem mais velhas que o vídeo. Mais novas, são de um render que
    começou depois e não terminou.
    """
    props = video.with_name(_PROPS_DA_CAMADA)
    try:
        if props.stat().st_mtime_ns > video.stat().st_mtime_ns:
            return None
    except OSError:
        return None
    dados = _json(props)
    return LegendaDoRender(dados["captions"], "") if dados and "captions" in dados else None


def _arquivo(video: Path) -> Path:
    return video.with_name(f"{video.name}.legenda.json")


def _json(arquivo: Path) -> dict | None:
    try:
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return dados if isinstance(dados, dict) else None
