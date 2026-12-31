"""O vídeo do corte em que a Pós toca um motivo da nota do bruto, e os trechos dele (RN-80).

O bruto, sempre que está no disco: é nele que a correção aparece primeiro. O vídeo final só
entra quando o bruto foi apagado e ele mostra os mesmos trechos que a nota avaliou; com outros,
a emenda de que ela fala não está lá, e ouvi-lo enganaria.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from app.domain.compartilhado.tempo_da_live import Trecho, mesmos_trechos
from app.infrastructure import trechos_do_bruto
from app.models import Corte
from app.services.fala_do_bruto import bruto_em_disco
from app.services.render.origem_dos_artefatos import trechos_do_final

# Os nomes das fontes do player da Pós.
FonteDaPos = Literal["raw", "final"]


@dataclass(frozen=True)
class VideoDaPos:
    fonte: FonteDaPos
    trechos: list[Trecho]


def video_da_nota(corte: Corte, da_nota: Sequence[Trecho]) -> VideoDaPos | None:
    """`None` = não há vídeo em que se saiba onde os motivos desta nota tocam."""
    bruto = bruto_em_disco(corte.arquivo_clip_path, corte.projeto_id)
    if bruto:
        trechos = trechos_do_bruto.ler_trechos(bruto)
        return VideoDaPos("raw", trechos) if trechos else None
    do_final = trechos_do_final(corte)
    if do_final and mesmos_trechos(do_final, da_nota):
        return VideoDaPos("final", do_final)
    return None
