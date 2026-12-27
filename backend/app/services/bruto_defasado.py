"""O bruto ainda reflete os trechos do corte? (D-1044)

O bruto sai dos desvios e do arranjo daquele instante, e o render parte dele. Riscar
um trecho depois disso muda o líquido na tela e não muda o vídeo, sem nada avisar.
Aqui se compara o que foi cortado (`trechos_do_bruto`, D-1027) com o que sairia hoje.
A sincronia (RN-64) entra na mesma pergunta. Só avisa: quem decide regerar é o operador.
"""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

from app.domain.corte.segment_calculator import mesclar_desvios_sobrepostos
from app.domain.corte.sincronia_por_parte import recortar_nos_trechos
from app.infrastructure import trechos_do_bruto
from app.infrastructure.trechos_do_bruto import SincroniaAplicada
from app.models import Corte, Projeto
from app.services.export import (
    _desvios_do_corte,
    _intervalo_dentro_do_video,
    _segmentos_do_bruto,
)
from app.services.sincronia_do_bruto import ler_partes_do_corte

# O registro guarda 3 casas; acima disto é mudança de verdade, não arredondamento.
_FOLGA_SEG = 0.01


def sincronia_ficou_para_tras(corte: Corte, bruto: Path) -> bool:
    """`True` quando a sincronia do corte mudou depois do bruto: a do corte inteiro ou a
    das partes que o bruto mostra. Parte fora dos trechos dele não muda vídeo nenhum."""
    trechos = trechos_do_bruto.ler_editados(bruto)
    if trechos is None:
        return False
    ajuste_do_bruto = trechos_do_bruto.ler_audio_offset_ms(bruto)
    ajuste_de_hoje = int(getattr(corte, "audio_offset_ms", 0) or 0)
    if ajuste_do_bruto is not None and ajuste_do_bruto != ajuste_de_hoje:
        return True
    aplicada = trechos_do_bruto.ler_sincronia(bruto)
    de_hoje = [asdict(p) for p in recortar_nos_trechos(ler_partes_do_corte(corte), trechos)]
    if aplicada is None:
        return bool(de_hoje)
    if not ajuste_de_hoje:
        de_hoje = [p for p in de_hoje if p in aplicada.partes or not _ja_esta_assim(p, aplicada)]
    return de_hoje != aplicada.partes


def _ja_esta_assim(parte: dict[str, Any], aplicada: SincroniaAplicada) -> bool:
    """A parte "como está na live" onde o bruto não corrigiu nada: refazê-lo daria o mesmo.

    É o que o operador grava ao dispensar o aviso da webcam atrasada (RN-64). Só vale sem
    ajuste do corte inteiro: com ele, a parte zerada move a imagem.
    """
    return parte["atraso_ms"] == 0 and not any(
        de < parte["fim_seg"] and ate > parte["inicio_seg"] for de, ate in aplicada.webcam
    )


def bruto_ficou_para_tras(corte: Corte, projeto: Projeto, bruto: Path) -> bool:
    """`True` quando o corte de hoje cortaria outros trechos que os do bruto no disco.

    Bruto sem registro (de antes da D-1027, ou ilegível) não dá alarme: sem saber o
    que foi cortado, avisar seria chute. O mesmo vale para o desvio ilegível: o aviso
    não pode derrubar a rota de status, que a tela lê para saber da geração.
    """
    cortados = trechos_do_bruto.ler_editados(bruto)
    if cortados is None:
        return False
    try:
        desvios = mesclar_desvios_sobrepostos(_desvios_do_corte(corte, corte.id))
        inicio, fim = _intervalo_dentro_do_video(corte, projeto)
        atuais = _segmentos_do_bruto(corte, inicio, fim, desvios)
    except ValueError:
        return False
    if len(cortados) != len(atuais):
        return True
    return any(
        abs(ci - ai) > _FOLGA_SEG or abs(cf - af) > _FOLGA_SEG
        for (ci, cf), (ai, af) in zip(cortados, atuais, strict=True)
    )
