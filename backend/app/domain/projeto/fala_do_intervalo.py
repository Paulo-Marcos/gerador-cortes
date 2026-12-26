"""O que foi dito na live entre dois instantes (RN-60)."""

from __future__ import annotations

from app.domain.projeto.entidades_da_legenda import decodificar_entidades_da_legenda
from app.domain.projeto.transcricao_utils import limpar_e_ordenar_transcricao


def fala_do_intervalo(transcricao: list[dict], inicio_seg: float, fim_seg: float) -> str:
    """As palavras ditas em `[inicio_seg, fim_seg)`, na ordem da live.

    Vale o tempo de cada palavra (D-337). Na linha antiga, sem ele, o tempo é repartido
    por igual entre as palavras dela, como a tela faz ao mostrar a fala de um trecho.
    """
    return " ".join(
        texto
        for linha in limpar_e_ordenar_transcricao(transcricao)
        for texto, instante in palavras_com_tempo(linha)
        if inicio_seg <= instante < fim_seg
    )


def palavras_com_tempo(linha: dict) -> list[tuple[str, float]]:
    """Cada palavra da linha e o instante dela na live."""
    if linha.get("palavras"):
        return [
            (decodificar_entidades_da_legenda(p["texto"]).strip(), float(p["inicio_seg"]))
            for p in linha["palavras"]
        ]
    textos = linha["texto"].split()
    passo = (linha["end"] - linha["start"]) / len(textos)
    return [(texto, linha["start"] + i * passo) for i, texto in enumerate(textos)]
