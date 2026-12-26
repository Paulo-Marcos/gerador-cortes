"""A hashtag do canal nos metadados do corte (RN-78).

O molde editorial manda a IA abrir as hashtags com `seucanal`. É um marcador: o corpo da
skill mora no banco de cada canal e não sabe o nome dele. Quem sabe é o app, e a troca
acontece na gravação, por onde passa toda resposta, da IA ou colada pelo operador.
"""

import unicodedata

MARCADOR_DO_CANAL = "seucanal"


def _como_hashtag(texto: str) -> str:
    """Minúsculas, sem acento, espaço nem pontuação: o que a plataforma aceita numa tag."""
    decomposto = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in decomposto if c.isalnum()).lower()


def eh_o_marcador(termo: str) -> bool:
    """Se o termo é o marcador, em qualquer grafia que a plataforma leia como `#seucanal`.

    >>> eh_o_marcador("@Seu Canal"), eh_o_marcador("seu canal favorito")
    (True, False)
    """
    return _como_hashtag(termo) == MARCADOR_DO_CANAL


def trocar_marcador_do_canal(termos: list | None, nome_do_canal: str) -> list[str]:
    """Os termos com o nome do canal no lugar do marcador; o resto fica como veio.

    Sem nome próprio (vazio ou ainda o "Seu Canal" do exemplo), o marcador sai e nada
    entra: melhor sem hashtag do canal que com uma de mentira.

    >>> trocar_marcador_do_canal(["seucanal", "politica"], "@ateuinforma")
    ['ateuinforma', 'politica']
    >>> trocar_marcador_do_canal(["Seu Canal", "ateuinforma"], "Ateu Informa")
    ['ateuinforma']
    >>> trocar_marcador_do_canal(["seucanal", "politica"], "")
    ['politica']
    """
    marca = "" if eh_o_marcador(nome_do_canal) else _como_hashtag(nome_do_canal)
    trocados = [marca if eh_o_marcador(termo) else termo for termo in map(str, termos or [])]
    # A IA pode ter escrito o nome do canal além do marcador: ele entra uma vez só.
    do_canal = [i for i, termo in enumerate(trocados) if _como_hashtag(termo) == marca]
    return [t for i, t in enumerate(trocados) if t and i not in do_canal[1:]]
