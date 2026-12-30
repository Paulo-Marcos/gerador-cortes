"""O metadado do corte como a tela o lê (D-722).

As listas (tags, opções de título, opções de texto da capa) ficam gravadas como
JSON, e parte delas vem da resposta da IA sem conferência. Na leitura, cada uma
vira lista de textos: o que não for lista some, e item nulo sai.

Aqui também mora o título que sai para o público (D-1021): o `titulo_proposto`
é a etiqueta da curadoria, e o título de publicação é o gerado no metadado.

E o que a geração pode gravar sem pedido de substituir (D-1043): só o que falta.
"""

import json

from app.domain.compartilhado.titulo_provisorio import (
    cita_o_rotulo,
    e_provisorio,
    resumo_de_verdade,
    titulo_de_verdade,
)
from app.domain.corte.capitulos import (
    MINIMO_DE_CAPITULOS,
    segundos_do_tempo,
    tempo_do_capitulo,
)
from app.domain.corte.reading_metadata import (
    remover_emojis_texto_capa,
    remover_prefixo_leitura_titulo,
)

FALTA_O_TITULO = (
    "Este corte ainda não tem título nem texto de capa. Gere os metadados antes de gerar a capa."
)

_CAMPOS_EM_LISTA = {"tags_youtube", "opcoes_titulo", "opcoes_texto_capa"}


def rotulo_de_corte_manual(posicao: int) -> str:
    """O nome de quem nasceu sem título: serve para se achar na lista, não para publicar."""
    return f"Corte manual #{posicao}"


def titulo_de_publicacao(titulo_gerado: str | None, titulo_proposto: str | None) -> str:
    """O título que vai para o público, ou vazio se o corte ainda não tem um (RN-33).

    Vale o gerado, sem o 🔥, que é marca interna. Sem ele, vale o proposto. O
    rótulo provisório nunca vale, e pode estar nos dois campos: ligar o Fire antes
    de gerar copia o proposto para o metadado.

    >>> titulo_de_publicacao("🔥 Por que Hegel?", "Corte manual #3")
    'Por que Hegel?'
    >>> titulo_de_publicacao("", "Hegel de cabeça para baixo")
    'Hegel de cabeça para baixo'
    >>> titulo_de_publicacao("🔥 Corte manual #3", "Corte manual #3")
    ''
    """
    for candidato in (titulo_gerado, titulo_proposto):
        titulo = remover_emojis_texto_capa(candidato or "")
        # Marcar como Leitura prefixa o que estiver no metadado, inclusive o rótulo copiado.
        if titulo and not e_provisorio(remover_prefixo_leitura_titulo(titulo)):
            return titulo
    return ""


def titulo_gravado(metadado) -> str | None:
    """O título do metadado como está gravado, com o 🔥; `None` se for só a cópia do rótulo."""
    if metadado is None:
        return None
    provisorio = metadado.titulo_youtube and not titulo_de_publicacao(metadado.titulo_youtube, "")
    return None if provisorio else metadado.titulo_youtube


def titulo_do_corte(corte) -> str:
    """O título de verdade do corte, para a IA e a capa lerem (RN-33).

    A etiqueta da curadoria vem primeiro, porque é a ideia de quem propôs o corte; se ela
    é o rótulo provisório, vale o título gerado no metadado. Sem nenhum dos dois, vazio.
    """
    metadado = getattr(corte, "metadado", None)
    return titulo_de_verdade(corte.titulo_proposto) or titulo_de_publicacao(
        metadado.titulo_youtube if metadado else "", ""
    )


def resumo_do_corte(corte) -> str:
    """O resumo que a IA e a legenda do TikTok leem: sem a frase automática (RN-33)."""
    return resumo_de_verdade(corte.resumo)


def leva_o_rotulo(prompt: str | None, corte, metadado) -> bool:
    """Se o prompt da capa cita o nome provisório, e não o título ou o texto de capa (RN-33)."""
    nomes = (
        corte.titulo_proposto,
        metadado and metadado.titulo_youtube,
        metadado and metadado.texto_capa,
    )
    return all(cita_o_rotulo(prompt, nome) for nome in nomes)


def prompt_da_capa_gravado(corte, metadado) -> str:
    """O prompt da capa do YouTube, ou vazio se foi escrito em cima do nome provisório."""
    prompt = (metadado and metadado.prompt_thumbnail) or ""
    return "" if leva_o_rotulo(prompt, corte, metadado) else prompt


def titulo_para_a_capa(corte, metadado) -> str:
    """O título de verdade que a capa anuncia: aqui o gerado vem antes da etiqueta (RN-33)."""
    return titulo_de_publicacao(metadado and metadado.titulo_youtube, corte.titulo_proposto)


def impedimento_da_capa(titulo: str, texto_capa: str | None) -> str:
    """Por que o prompt da capa não pode ser escrito agora, ou vazio (RN-33).

    `titulo` já é o de verdade. Só trava sem ele e sem texto de capa: a IA inventaria a
    manchete. Subir a arte pronta não passa por aqui.

    >>> impedimento_da_capa("", "🔥") == FALTA_O_TITULO
    True
    >>> impedimento_da_capa("", "A CONTA NÃO FECHA")
    ''
    """
    if titulo or remover_emojis_texto_capa(texto_capa or ""):
        return ""
    return FALTA_O_TITULO


def formatar_bloco_capitulos(chapters: list | None) -> str:
    """Monta o bloco 'Capítulos:' da descrição a partir dos chapters da IA (D-342).

    Cada item é ``{"inicio": "MM:SS", "titulo": str}``. O YouTube só ativa
    capítulos se o primeiro for ``00:00`` e houver **pelo menos 3** timestamps
    crescentes — então, diante de lista vazia, curta ou malformada, devolvemos
    ``""`` (nenhum bloco) em vez de um bloco quebrado que só polui a descrição.
    """
    if not chapters or len(chapters) < MINIMO_DE_CAPITULOS:
        return ""
    linhas: list[str] = []
    for cap in chapters:
        if not isinstance(cap, dict):
            return ""
        inicio = str(cap.get("inicio", "")).strip()
        titulo = str(cap.get("titulo", "")).strip()
        if not inicio or not titulo:
            return ""
        # "0:00" vale: sem isto, a lista inteira sumia por um dígito (RN-74).
        segundos = segundos_do_tempo(inicio)
        linhas.append(f"{inicio if segundos is None else tempo_do_capitulo(segundos)} {titulo}")
    if not linhas[0].startswith("00:00"):
        return ""
    return "Capítulos:\n" + "\n".join(linhas)


def lista_de_textos(gravado: str | None) -> list[str]:
    try:
        valor = json.loads(gravado or "[]")
    except (TypeError, ValueError):
        return []
    if not isinstance(valor, list):
        return []
    return [item if isinstance(item, str) else str(item) for item in valor if item is not None]


def _titulo_foi_escrito(titulo: str | None, titulo_proposto: str | None) -> bool:
    """Se há título de verdade no metadado, e não a cópia do proposto.

    Ligar o Fire antes de gerar copia o proposto para o metadado (RN-33), e essa
    cópia não pode impedir a geração do título. Quem digitar exatamente o proposto
    cai no mesmo caso: os dois textos são iguais, não há como separar.
    """
    limpo = remover_prefixo_leitura_titulo(remover_emojis_texto_capa(titulo or ""))
    if not limpo or e_provisorio(limpo):
        return False
    return limpo != remover_emojis_texto_capa(titulo_proposto or "")


def _tem_texto(campo: str, gravado: str | None, titulo_proposto: str | None) -> bool:
    if campo == "titulo_youtube":
        return _titulo_foi_escrito(gravado, titulo_proposto)
    if campo in _CAMPOS_EM_LISTA:
        return bool(lista_de_textos(gravado))
    # O Fire grava o 🔥 na capa ainda vazia: só emoji não é texto.
    return bool(remover_emojis_texto_capa(gravado or ""))


def so_o_que_falta(
    gerados: dict[str, str], gravados: dict[str, str | None], titulo_proposto: str | None
) -> dict[str, str]:
    """Os campos gerados que o metadado ainda não tem: o que já tem texto fica intacto.

    >>> so_o_que_falta(
    ...     {"titulo_youtube": "Da IA", "descricao_youtube": "Da IA"},
    ...     {"titulo_youtube": "Meu título", "descricao_youtube": ""},
    ...     "Proposto",
    ... )
    {'descricao_youtube': 'Da IA'}
    """
    return {
        campo: valor
        for campo, valor in gerados.items()
        if not _tem_texto(campo, gravados.get(campo), titulo_proposto)
    }
