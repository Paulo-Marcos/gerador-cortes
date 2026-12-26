"""As marcas do corte que dão a cor do vídeo e da capa (RN-75, D-1343).

Fire e Leitura já escolhiam a moldura da capa (`moldura_thumbnail`) e os emojis do
texto dela. O palco limpo e o acento dos cards leem o MESMO par. As cores moram no
renderer (`youtube-bg/luzes-do-palco.ts`), que a prévia também usa; daqui só sai
quais marcas o corte tem.
"""

from __future__ import annotations

from typing import Any


def marcas_para_renderer(is_fire: Any, is_leitura: Any) -> dict[str, bool]:
    """O `marcas` dos props do renderer.

    O banco guarda `is_leitura` como 0/1 e o contrato do renderer pede booleano.

    Exemplo:
        >>> marcas_para_renderer(True, 0)
        {'fire': True, 'leitura': False}
    """
    return {"fire": bool(is_fire), "leitura": bool(is_leitura)}


SEM_MARCAS = marcas_para_renderer(False, False)
