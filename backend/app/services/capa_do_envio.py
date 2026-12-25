"""A capa que vai ao YouTube é a atual, lida antes de o vídeo subir (RN-51).

O render final deixa uma cópia da capa em `upload_ready/`. Ela é uma foto daquele momento:
trocar a capa depois não a atualiza. Por isso ninguém aqui a procura, nem como reserva. Se a
atual não se deixa ler, quem envia recusa com o motivo.
"""

from __future__ import annotations

import io
from pathlib import Path

from app.core.channel_paths import resolver_do_projeto
from app.domain.publicacao.trava_de_capa import YOUTUBE_LONGO, exigir_capa
from app.infrastructure.imagem.thumbnail_encode import preparar_para_youtube
from PIL import Image


class CapaIlegivel(Exception):
    """A capa está gravada no banco, mas o arquivo não serve; a mensagem diz por quê."""


def ler(caminho: Path) -> bytes:
    """Os bytes da capa, conferidos como imagem inteira; levanta `CapaIlegivel`."""
    try:
        dados = caminho.read_bytes()
    except FileNotFoundError as exc:
        raise CapaIlegivel("o arquivo não está mais no disco") from exc
    except OSError as exc:
        raise CapaIlegivel("o arquivo não abre") from exc
    if not dados:
        raise CapaIlegivel("o arquivo está vazio")
    try:
        with Image.open(io.BytesIO(dados)) as imagem:
            # `open` só lê o cabeçalho: é o `load` que acusa o arquivo pela metade.
            imagem.load()
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise CapaIlegivel("o arquivo não é uma imagem inteira") from exc
    return dados


def motivo_para_nao_ler(caminho: Path) -> str:
    """Por que esta capa não pode ir, ou vazio."""
    try:
        ler(caminho)
    except CapaIlegivel as exc:
        return str(exc)
    return ""


def preparar_a_do_corte(
    gravada: str | None, projeto_id: str, *, sem_capa: bool
) -> tuple[bytes, str] | None:
    """`(bytes, mimetype)` da capa atual do corte, prontos para o YouTube.

    `None` quando o corte não tem capa, caso que a validação já decidiu, ou quando ela não se
    deixa ler e o operador mandou publicar assim mesmo.
    """
    if not gravada:
        return None
    try:
        dados = ler(resolver_do_projeto(gravada, projeto_id))
    except CapaIlegivel as exc:
        exigir_capa(YOUTUBE_LONGO, tem_capa=False, forcado=sem_capa, motivo=str(exc))
        return None
    preparada, mimetype, _nota = preparar_para_youtube(dados)
    return preparada, mimetype
