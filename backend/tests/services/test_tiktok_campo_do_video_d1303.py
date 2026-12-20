"""D-1303: o TikTok trocou a "placa" do campo que recebe o vídeo.

O robô acha o `<input type=file>` escondido pelo atributo `accept`. Medido em
19/12/2026 no Edge do robô da PROD: a página de upload abre em 2,7 s, logada, e
o campo está lá, mas o `accept` virou uma lista de extensões. O seletor antigo,
que pedia `video` no `accept`, achava zero campos, e o lote parava com "a pagina
de upload nao carregou".

O seletor é CSS puro (D-544) e só usa `[accept*="..."]`, que é "contém o
trecho". Por isso dá para conferir contra os valores medidos sem navegador: o
teste interpreta exatamente esse operador e recusa qualquer outra forma.
"""

import re

from app.services import tiktok_studio

# O `accept` do campo do vídeo, copiado da página de 19/12/2026.
ACCEPT_MEDIDO_EM_DEZEMBRO = ".mp4,.mov,.mkv,.webm,.m4v,.avi,.wmv,.mpg,.mpeg"

_ALTERNATIVA = re.compile(r'^input\[type="file"\]((?:\[accept\*="[^"]+"\])+)$')
_TRECHO = re.compile(r'\[accept\*="([^"]+)"\]')


def _casa(seletor: str, accept: str) -> bool:
    """Um `<input type=file accept=...>` casa com o seletor? Só `*=` é aceito."""
    for alternativa in (parte.strip() for parte in seletor.split(",")):
        forma = _ALTERNATIVA.match(alternativa)
        assert forma, f"forma fora do que o teste sabe ler: {alternativa!r}"
        if all(trecho in accept for trecho in _TRECHO.findall(forma.group(1))):
            return True
    return False


SELETOR = tiktok_studio.SELETORES["campo_do_arquivo"]


def test_acha_o_campo_da_pagina_de_dezembro():
    assert _casa(SELETOR, ACCEPT_MEDIDO_EM_DEZEMBRO)


def test_continua_achando_o_campo_com_mime_de_video():
    """O TikTok testa versões por conta: a placa antiga pode voltar."""
    assert _casa(SELETOR, "video/*")
    assert _casa(SELETOR, "video/mp4,video/quicktime")


def test_nao_confunde_com_o_campo_da_capa():
    """O campo da capa nasce no lugar do vídeo e aceita só imagem: o motivo de
    filtrar por `accept`, e não pegar o primeiro input de arquivo."""
    assert not _casa(SELETOR, "image/*")
    assert not _casa(SELETOR, ".jpg,.jpeg,.png,.webp")
