"""RN-51: vídeo sem capa não vai ao YouTube nem ao TikTok, salvo se forçado (#566).

A RN-26 cuida de QUEM aperta Publicar; esta vem antes e decide se o vídeo sai do
app. Sem ela o robô subia o corte sem a capa vertical, deixava a aba pronta, e o
post ia ao ar com um quadro qualquer no clique do operador.

O Instagram fica fora de propósito: a demanda é do YouTube e do TikTok.
"""

from __future__ import annotations

from app.domain.compartilhado.erros import PedidoInvalido
from app.domain.publicacao.publicacao import Plataforma

# O vídeo longo do YouTube não é uma `Plataforma` (sobe por `services/youtube`).
YOUTUBE_LONGO = "youtube"

# Por destino travado, o que falta. O corte no TikTok nomeia a capa vertical: ele
# pode ter a do YouTube, que não serve lá (D-522).
_O_QUE_FALTA = {
    YOUTUBE_LONGO: "Este corte não tem capa e não foi para o YouTube.",
    Plataforma.YOUTUBE_SHORTS.value: "Este short não tem capa e não foi para o YouTube.",
    Plataforma.TIKTOK.value: "Este short não tem capa e não foi para o TikTok.",
    Plataforma.TIKTOK_HORIZONTAL.value: (
        "Este corte não tem a capa vertical do TikTok e não foi para lá."
    ),
}

# A capa existe no cadastro, mas o arquivo não se deixa ler (só o YouTube confere).
_ILEGIVEL = {
    YOUTUBE_LONGO: "Não deu para ler a capa atual deste corte: {motivo}. "
    "Ele não foi para o YouTube.",
    Plataforma.YOUTUBE_SHORTS.value: "Não deu para ler a capa atual deste short: {motivo}. "
    "Ele não foi para o YouTube.",
}


class SemCapa(PedidoInvalido):
    """O vídeo não tem capa e o operador não pediu para publicar assim mesmo."""

    codigo = "sem_capa"


def exigir_capa(destino: str, *, tem_capa: bool, forcado: bool, motivo: str = "") -> bool:
    """Levanta `SemCapa`, ou diz se o vídeo vai sem capa porque o operador forçou.

    `motivo` é por que a capa gravada não se deixou ler; vazio, o vídeo não tem capa.

    >>> exigir_capa("tiktok", tem_capa=True, forcado=False)
    False
    >>> exigir_capa("tiktok", tem_capa=False, forcado=True)
    True
    >>> exigir_capa("instagram_reels", tem_capa=False, forcado=False)
    False
    """
    if tem_capa or destino not in _O_QUE_FALTA:
        return False
    if not forcado:
        if motivo and destino in _ILEGIVEL:
            falta, saida = _ILEGIVEL[destino].format(motivo=motivo), "Troque a capa"
        else:
            falta, saida = _O_QUE_FALTA[destino], "Gere a capa"
        raise SemCapa(f'{falta} {saida}, ou escolha "Publicar sem capa".')
    return True
