"""RN-51: vídeo sem capa não vai ao YouTube nem ao TikTok, salvo se forçado (#566).

A RN-26 cuida de QUEM aperta Publicar; esta vem antes e decide se o vídeo sai do
app. Sem ela o robô subia o corte sem a capa vertical, deixava a aba pronta, e o
post ia ao ar com um quadro qualquer no clique do operador.

O Instagram fica fora de propósito: a demanda é do YouTube e do TikTok.
"""

from __future__ import annotations

from app.domain.compartilhado.erros import PedidoInvalido
from app.domain.publicacao.publicacao import LIMITES, Plataforma

# O vídeo longo do YouTube não é uma `Plataforma` (sobe por `services/youtube`).
YOUTUBE_LONGO = "youtube"

_ROTULOS = {
    YOUTUBE_LONGO: "YouTube",
    **{
        p.value: LIMITES[p].rotulo
        for p in (Plataforma.YOUTUBE_SHORTS, Plataforma.TIKTOK, Plataforma.TIKTOK_HORIZONTAL)
    },
}


class SemCapa(PedidoInvalido):
    """O vídeo não tem capa e o operador não pediu para publicar assim mesmo."""


def exigir_capa(destino: str, *, tem_capa: bool, forcado: bool) -> bool:
    """Levanta `SemCapa`, ou diz se o vídeo vai sem capa porque o operador forçou.

    >>> exigir_capa("tiktok", tem_capa=True, forcado=False)
    False
    >>> exigir_capa("tiktok", tem_capa=False, forcado=True)
    True
    >>> exigir_capa("instagram_reels", tem_capa=False, forcado=False)
    False
    """
    if tem_capa or destino not in _ROTULOS:
        return False
    if not forcado:
        raise SemCapa(
            f"Este vídeo não tem capa e não foi para o {_ROTULOS[destino]}. "
            'Gere a capa, ou escolha "Publicar sem capa".'
        )
    return True
