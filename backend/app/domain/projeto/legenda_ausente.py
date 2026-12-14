"""Por que a legenda do YouTube não veio (D-444, D-1286, RN-48).

Duas causas deixam a pasta `subtitles/` vazia e pedem coisas opostas ao operador:
o YouTube ainda não gerou a legenda (esperar horas) ou recusou entregá-la com
HTTP 429 (ela existe; a recusa é deste computador, agora). Antes, as duas diziam
"ainda não publicou".
"""

import re

from app.domain.projeto.transcricao_utils import TranscricaoIndisponivelError

_HTTP_429 = re.compile(r"HTTP Error 429", re.IGNORECASE)


class LegendaBloqueadaError(TranscricaoIndisponivelError):
    """O YouTube recusou o download da legenda com HTTP 429.

    É legenda indisponível: quem já trata uma (o projeto em `erro`, o 400 do
    "Refazer transcrição") trata a outra sem mudar.
    """


def foi_bloqueada(saida_do_ytdlp: str) -> bool:
    """Se a saída do yt-dlp traz o 429 do YouTube."""
    return bool(_HTTP_429.search(saida_do_ytdlp))


def motivo_da_legenda_que_nao_veio(*, bloqueada: bool) -> TranscricaoIndisponivelError:
    if bloqueada:
        return LegendaBloqueadaError(
            "O YouTube bloqueou o download da legenda (HTTP 429, pedidos demais deste "
            "computador). Não é falta de legenda: ela existe, mas o YouTube recusou "
            "entregá-la agora. O vídeo já está baixado: tente 'Refazer transcrição' "
            "mais tarde."
        )
    return TranscricaoIndisponivelError(
        "O YouTube ainda não publicou as legendas automáticas deste vídeo. "
        "É o normal em live recém-encerrada: a geração pode levar horas. "
        "O vídeo já está baixado — quando as legendas saírem, use "
        "'Refazer transcrição' para concluir sem baixar de novo."
    )
