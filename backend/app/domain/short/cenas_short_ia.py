"""A fala do short, recortada da transcrição do bruto para as IAs que leem o trecho.

O gancho, o post e a capa leem a fala DESTE short. A transcrição do bruto conta o
tempo a partir do zero do bruto; se o prompt levasse os `[MM:SS]` dele, todo
instante que a IA devolvesse voltaria deslocado pelo início do trecho, sem nada
apontando para a conversão.

A saída é não converter nada: a janela é recortada e zerada ANTES do prompt, e o
modelo lê um relógio que começa em `00:00`. A conversão que não existe é a que
não pode divergir.

O nome do módulo vem das cenas do short (D-497), a primeira IA a ler o trecho; as
cenas saíram do app e o recorte ficou.

Sem I/O.
"""

from __future__ import annotations


def recortar_transcricao(segmentos: list[dict], inicio_seg: float, fim_seg: float) -> list[dict]:
    """Os segmentos dentro da janela do short, com o relógio zerado nela.

    Um segmento entra se QUALQUER parte dele cai na janela — a fala que começa
    dois segundos antes do corte é a que abre o short, e deixá-la de fora daria
    ao modelo um começo que o espectador não vai ouvir.

    O `start` volta relativo ao início do short, podendo ser negativo para essa
    fala que começou antes. Zerá-lo mentiria sobre onde ela está.

    Exemplo (a fala que atravessa o corte entra com `start` negativo):
        >>> recortar_transcricao(
        ...     [
        ...         {"start": 0.0, "fim": 4.0, "texto": "longe"},
        ...         {"start": 8.0, "fim": 11.0, "texto": "atravessa"},
        ...         {"start": 12.0, "fim": 15.0, "texto": "dentro"},
        ...         {"start": 99.0, "fim": 102.0, "texto": "depois"},
        ...     ],
        ...     10.0,
        ...     20.0,
        ... )
        [{'start': -2.0, 'fim': 11.0, 'texto': 'atravessa'}, {'start': 2.0, 'fim': 15.0, 'texto': 'dentro'}]
    """
    if fim_seg <= inicio_seg:
        return []

    recortados: list[dict] = []
    for indice, segmento in enumerate(segmentos):
        comeco = _numero(segmento.get("start", segmento.get("inicio")))
        if comeco is None:
            continue
        # Sem `fim` no segmento, ele vale até o começo do próximo — é como o
        # resto do projeto lê uma transcrição por segmentos.
        termino = _numero(segmento.get("fim", segmento.get("end")))
        if termino is None:
            proximo = segmentos[indice + 1] if indice + 1 < len(segmentos) else None
            termino = _numero(proximo.get("start", proximo.get("inicio"))) if proximo else None
        if termino is None:
            termino = comeco

        if termino < inicio_seg or comeco > fim_seg:
            continue

        copia = dict(segmento)
        copia["start"] = round(comeco - inicio_seg, 2)
        copia.pop("inicio", None)
        recortados.append(copia)
    return recortados


def recortar_transcricao_varios(
    segmentos: list[dict], janelas: list[tuple[float, float, float]]
) -> list[dict]:
    """A fala de VARIAS janelas, cada uma no lugar que ocupa no short (D-604).

    Existe porque um short passou a poder ser uma colagem de pedacos
    descontinuos, e todo consumidor de IA daqui — o gancho, o post, a etiqueta
    da capa — recebia a janela inteira `[inicio, fim]`.

    Com buraco no meio, aquela janela inclui a fala que o operador TIROU FORA. O
    defeito nao seria um erro: seria o modelo prometendo no gancho um assunto que
    o video nao contem, e ninguem ligando uma coisa a outra.

    Cada janela e `(inicio, fim, offset)` — onde ela pega no bruto e em que
    instante do SHORT ela entra. A ordem e a das janelas (o short pode abrir com
    o pedaco que vem depois na live); a saida sai ordenada pelo tempo do short.

    Exemplo — a fala dos 12s abre, e a dos 2s vem depois:
        >>> fala = [
        ...     {"start": 2.0, "fim": 4.0, "texto": "primeira"},
        ...     {"start": 12.0, "fim": 14.0, "texto": "segunda"},
        ... ]
        >>> recortar_transcricao_varios(fala, [(10.0, 20.0, 0.0), (0.0, 5.0, 10.0)])
        [{'start': 2.0, 'fim': 14.0, 'texto': 'segunda'}, {'start': 12.0, 'fim': 4.0, 'texto': 'primeira'}]

    Uma janela so devolve o mesmo que `recortar_transcricao`:
        >>> recortar_transcricao_varios(fala, [(0.0, 5.0, 0.0)])
        [{'start': 2.0, 'fim': 4.0, 'texto': 'primeira'}]
    """
    recortados: list[dict] = []
    for inicio, fim, offset in janelas:
        for copia in recortar_transcricao(segmentos, inicio, fim):
            copia["start"] = round(copia["start"] + offset, 2)
            recortados.append(copia)
    return sorted(recortados, key=lambda c: c["start"])


def _numero(valor: object) -> float | None:
    try:
        return float(valor)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
