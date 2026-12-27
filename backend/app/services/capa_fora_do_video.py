"""A capa do TikTok tirada de um quadro ainda é do vídeo pronto? (RN-76)

O segundo do vídeo não serve para comparar: um trecho removido antes dele muda o segundo sem
mudar o quadro. Por isso o quadro é situado na live, com os trechos que o vídeo registrou.
"""

from collections.abc import Sequence

from app.domain.compartilhado.tempo_da_live import Trecho, instante_na_live
from app.domain.short.janela_na_live import mostra
from app.models import Corte, MetadadoCorte
from app.services.render.origem_dos_artefatos import trechos_do_final


def situar_quadro(
    corte: Corte, instante_seg: float, antes: Sequence[Trecho] | None
) -> float | None:
    """O ponto da live do quadro tirado aos `instante_seg`, ou `None` se não se sabe.

    `antes` são os trechos lidos antes de tirar o quadro: se o vídeo foi trocado no meio, o
    quadro pode ser de qualquer um dos dois.
    """
    if not antes or trechos_do_final(corte) != antes:
        return None
    return instante_na_live(instante_seg, antes)


def capa_tiktok_fora_do_video(meta: MetadadoCorte | None, corte: Corte | None) -> bool:
    """O quadro da capa saiu do vídeo pronto? Só avisa; sem certeza, cala."""
    if meta is None or corte is None or meta.capa_tiktok_na_live is None:
        return False
    video = trechos_do_final(corte)
    return bool(video) and not mostra(video, meta.capa_tiktok_na_live)
