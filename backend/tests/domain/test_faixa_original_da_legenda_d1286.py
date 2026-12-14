"""D-1286, RN-48: pedir ao YouTube só a faixa original da legenda, nunca a traduzida.

A live pVpYFXQS5Gk fala português, mas o YouTube passou a rotular a faixa
automática como inglês (`en-orig`). O app pedia `pt,pt-BR,pt-PT,en`: o `pt` virava
a tradução automática de uma fala tratada como inglês, que é lixo e toma HTTP 429.
"""

import re
from pathlib import Path

from app.domain.projeto.idioma_da_legenda import ordenar_por_idioma
from app.infrastructure.ytdlp import argv_da_legenda

_URL = "https://www.youtube.com/watch?v=pVpYFXQS5Gk"

# As chaves de `automatic_captions` do yt-dlp, nos dois rótulos que a live já teve:
# a original com `-orig`, a mesma sem o sufixo e as traduções para outros idiomas.
_ROTULADA_EM_INGLES = ["en-orig", "en", "pt", "pt-BR", "es", "fr", "live_chat"]
_ROTULADA_EM_PORTUGUES = ["pt-orig", "pt", "en", "pt-BR", "es", "live_chat"]


def _faixas_que_o_ytdlp_baixaria(disponiveis: list[str]) -> list[str]:
    """Como o yt-dlp casa o `--sub-lang`: cada item é regex, com `fullmatch`."""
    argv = argv_da_legenda(_URL, "json3", "sub")
    pedidos = argv[argv.index("--sub-lang") + 1].split(",")
    return [f for f in disponiveis if any(re.fullmatch(p, f, re.I) for p in pedidos)]


def test_a_live_rotulada_em_ingles_baixa_so_a_original():
    assert _faixas_que_o_ytdlp_baixaria(_ROTULADA_EM_INGLES) == ["en-orig"]


def test_a_live_rotulada_em_portugues_baixa_so_a_original():
    assert _faixas_que_o_ytdlp_baixaria(_ROTULADA_EM_PORTUGUES) == ["pt-orig"]


def test_nenhuma_traducao_e_pedida():
    traducoes = ["pt", "pt-BR", "pt-PT", "en", "es"]

    assert _faixas_que_o_ytdlp_baixaria(traducoes) == []


def test_a_original_recem_baixada_vence_a_traducao_velha_na_pasta():
    # O yt-dlp sobrescreve o idioma que pede, não os outros: o `sub.pt.json3`
    # traduzido de um download anterior continua em `subtitles/`.
    arquivos = [Path("sub.pt.json3"), Path("sub.en-orig.json3")]

    assert ordenar_por_idioma(arquivos)[0] == Path("sub.en-orig.json3")


def test_a_original_em_portugues_vem_antes_de_outra_original():
    arquivos = [Path("sub.en-orig.json3"), Path("sub.pt.json3"), Path("sub.pt-orig.json3")]

    assert ordenar_por_idioma(arquivos)[0] == Path("sub.pt-orig.json3")
