"""Quanto tempo uma cena precisa ficar em tela para dar para ler (D-1338, RN-56).

A duração vinha da IA, que recebia "4s a 7s" para qualquer cena, e ninguém a conferia
contra o texto: na PROD, listas de 50 palavras saíam em 7 s. Agora o texto manda.

A conta é achar o card e depois ler: 2 s + 1 s a cada 2,5 palavras (150 por minuto). As
referências de legenda pedem de 160 a 180 palavras por minuto (BBC) e até 17 caracteres por
segundo (Netflix), mas a legenda repete a fala. O card diz outra coisa enquanto o
apresentador continua falando, e o olho ainda divide o quadro com o vídeo: por isso o passo
é um pouco mais lento. É uma margem escolhida, não um número medido.

O tempo só cresce: a IA pode segurar a cena mais do que a leitura pede, nunca menos.
"""

from __future__ import annotations

from app.domain.compartilhado.time_convert import to_seg
from app.domain.corte.corte_mapper import normalizar_cena_remotion

SEGUNDOS_PARA_ACHAR_O_CARD = 2.0
PALAVRAS_POR_SEGUNDO = 2.5
# O card não pode virar parte do cenário. O texto que não cabe aqui é longo demais para um
# card, e é isso que o contrato do prompt pede à IA para evitar.
TEMPO_MAXIMO_SEG = 15.0
MAXIMO_DE_PALAVRAS = 30
# O vídeo limpo entre um card e o seguinte.
RESPIRO_ENTRE_CENAS_SEG = 1.0

# Vai no prompt pelo código, junto do contrato da origem: o scaffold é por canal e mora no
# banco. Passa pelo `.format` do scaffold: sem chaves.
CONTRATO_DO_TAMANHO = f"""

TAMANHO DO TEXTO DE CADA CENA (obrigatório, vale sobre a duração pedida acima):
Quem assiste lê o card enquanto ouve a fala, e o sistema aumenta o tempo em tela conforme o texto. Texto curto é o que faz a cena funcionar.
- No máximo {MAXIMO_DE_PALAVRAS} palavras por cena, somando todos os campos que aparecem no card, inclusive cada item de `itens` e de `marcos`. `frase_da_fala`, `quem_disse`, `motivo` e `ancoraLegendas` não aparecem e não contam.
- Passou do limite: corte o detalhe dos itens antes de cortar itens. Citação longa se reduz ao trecho decisivo, copiado literalmente, nunca reescrito.
- `duracao_s`: 2 segundos mais 1 segundo a cada 2,5 palavras."""

# A pergunta do chat tem o tempo dela (RN-30): o apresentador lê a mensagem em voz alta.
_TEM_TEMPO_PROPRIO = {"pergunta_chat"}

# O que cada tipo escreve no card do estilo limpo (`video-renderer/src/cenas-limpo`). Contar
# um campo que a tela não mostra seguraria a cena à toa.
_CAMPOS_COMUNS = ("texto", "subtexto", "contexto")
_CAMPOS_NA_TELA = {
    "barra_inferior": ("texto", "subtexto"),
    "citacao_autor": ("texto", "autor", "obra", "ano"),
    "comparativo_contraponto": ("rotuloA", "texto", "rotuloB", "subtexto"),
    "comparativo_enfase": ("rotuloA", "texto", "rotuloB", "subtexto"),
    "destaque_numerico": ("subtexto", "numero", "contexto", "fonte"),
    "ficha_biografica": (*_CAMPOS_COMUNS, "ano", "obra", "fonte"),
    "fonte_referencia": ("fonte", "subtexto"),
    "linha_tempo": ("texto",),
    "lista_enumerada": ("texto",),
    "marco_historico": (*_CAMPOS_COMUNS, "ano", "obra"),
}
_LISTAS_NA_TELA = {
    "linha_tempo": ("marcos", ("data", "titulo", "detalhe")),
    "lista_enumerada": ("itens", ("titulo", "detalhe")),
}
_ITENS_NA_TELA = 5


def palavras_na_tela(cena: dict) -> int:
    """Quantas palavras o espectador tem para ler no card desta cena."""
    tipo = str(cena.get("tipo") or "")
    textos = [cena.get(campo) for campo in _CAMPOS_NA_TELA.get(tipo, _CAMPOS_COMUNS)]
    if tipo in _LISTAS_NA_TELA:
        lista, campos = _LISTAS_NA_TELA[tipo]
        itens = [item for item in cena.get(lista) or [] if isinstance(item, dict)]
        textos += [item.get(campo) for item in itens[:_ITENS_NA_TELA] for campo in campos]
    return sum(len(str(texto).split()) for texto in textos if texto is not None)


def tempo_de_leitura(cena: dict) -> float:
    """O tempo de achar o card e ler o texto dele, até o teto."""
    leitura = SEGUNDOS_PARA_ACHAR_O_CARD + palavras_na_tela(cena) / PALAVRAS_POR_SEGUNDO
    return round(min(TEMPO_MAXIMO_SEG, leitura), 2)


def dar_tempo_de_leitura(cenas: list[dict], transcricao: list) -> list[dict]:
    """As cenas com o fim adiado até dar para ler; o início, que é da fala, não muda.

    `cenas` vem ordenada por início. O fim para um respiro antes da cena seguinte e no fim da
    fala do corte, e nunca volta para antes do que já era. A manual fica como o operador a
    deixou (RN-39).
    """
    fim_do_corte = _fim_da_fala(transcricao)
    prontas = []
    for indice, cena in enumerate(cenas):
        if cena.get("manual") is True or cena.get("tipo") in _TEM_TEMPO_PROPRIO:
            prontas.append(cena)
            continue
        tempos = normalizar_cena_remotion(cena)
        limites = [tempos["inicio"] + tempo_de_leitura(cena), fim_do_corte]
        if indice + 1 < len(cenas):
            seguinte = normalizar_cena_remotion(cenas[indice + 1])
            limites.append(seguinte["inicio"] - RESPIRO_ENTRE_CENAS_SEG)
        fim = round(max(tempos["fim"], min(limites)), 2)
        prontas.append(_com_o_fim(cena, fim) if fim > tempos["fim"] else cena)
    return prontas


def _com_o_fim(cena: dict, fim: float) -> dict:
    # O `fim_seg` vence o `fim` na leitura: onde ele existe, os dois mudam juntos.
    return {**cena, "fim": fim, **({"fim_seg": fim} if "fim_seg" in cena else {})}


def _fim_da_fala(transcricao: list) -> float:
    fins = [
        to_seg(trecho.get("end", trecho.get("fim")))
        for trecho in transcricao
        if isinstance(trecho, dict)
    ]
    return max(fins, default=0.0)
