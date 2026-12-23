"""Quanto tempo uma cena precisa ficar em tela para dar para ler (D-1338, RN-59).

A duração vinha da IA, que recebia "4s a 7s" para qualquer cena, e ninguém a conferia
contra o texto: na PROD, listas de 50 palavras saíam em 7 s. Agora o texto manda.

A conta é achar o card e depois ler, no ritmo do canal: cada canal tem o seu nível de
retenção, então o ritmo e o tempo máximo se escolhem na tela de Canais (ADR-0012). O padrão
são 150 palavras por minuto. As referências de legenda pedem de 160 a 180 (BBC) e até 17
caracteres por segundo (Netflix), mas a legenda repete a fala. O card diz outra coisa
enquanto o apresentador continua falando, e o olho ainda divide o quadro com o vídeo: por
isso o padrão é um pouco mais lento. É uma margem escolhida, não um número medido.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.compartilhado.erros import PedidoInvalido
from app.domain.compartilhado.time_convert import to_seg
from app.domain.corte.corte_mapper import normalizar_cena_remotion

SEGUNDOS_PARA_ACHAR_O_CARD = 2.0
# O vídeo limpo entre um card e o seguinte.
RESPIRO_ENTRE_CENAS_SEG = 1.0
SEGUNDOS_MINIMOS_DA_CENA = 4.0

# Fora destes limites o ajuste deixa de ser ritmo: mais rápido ninguém lê, e mais longo o
# card vira parte do cenário.
RITMO_MINIMO, RITMO_MAXIMO = 90, 240
TEMPO_MAXIMO_MENOR_SEG, TEMPO_MAXIMO_MAIOR_SEG = 6, 30


@dataclass(frozen=True)
class RitmoDeLeitura:
    """O quanto o canal segura o texto em tela."""

    palavras_por_minuto: int = 150
    tempo_maximo_seg: int = 15

    @property
    def palavras_por_cena(self) -> int:
        """O texto que cabe no tempo máximo, arredondado para baixo de 5 em 5."""
        leitura = self.tempo_maximo_seg - SEGUNDOS_PARA_ACHAR_O_CARD
        return max(5, int(leitura * self.palavras_por_minuto / 60) // 5 * 5)


RITMO_PADRAO = RitmoDeLeitura()


def ritmo_valido(palavras_por_minuto: int, tempo_maximo_seg: int) -> RitmoDeLeitura:
    """O ritmo pedido pela tela, recusado fora dos limites em vez de corrigido calado."""
    if not RITMO_MINIMO <= palavras_por_minuto <= RITMO_MAXIMO:
        raise PedidoInvalido(
            f"O ritmo de leitura vai de {RITMO_MINIMO} a {RITMO_MAXIMO} palavras por minuto."
        )
    if not TEMPO_MAXIMO_MENOR_SEG <= tempo_maximo_seg <= TEMPO_MAXIMO_MAIOR_SEG:
        raise PedidoInvalido(
            f"O tempo máximo da cena vai de {TEMPO_MAXIMO_MENOR_SEG} a "
            f"{TEMPO_MAXIMO_MAIOR_SEG} segundos."
        )
    return RitmoDeLeitura(palavras_por_minuto, tempo_maximo_seg)


def contrato_do_tamanho(ritmo: RitmoDeLeitura) -> str:
    """O pedido de texto curto, no ritmo do canal.

    Vai no prompt pelo código, depois do scaffold: ele é por canal e mora no banco, e um
    default novo não chegaria a quem já tem o seu. Passa pelo `.format` dele: sem chaves.
    """
    return f"""

TAMANHO DO TEXTO DE CADA CENA (obrigatório):
Quem assiste lê o card enquanto ouve a fala, e o sistema ajusta o tempo em tela conforme o texto. Texto curto é o que faz a cena funcionar.
- No máximo {ritmo.palavras_por_cena} palavras por cena, somando todos os campos que aparecem no card, inclusive cada item de `itens` e de `marcos`. `frase_da_fala`, `quem_disse`, `motivo` e `ancoraLegendas` não aparecem e não contam.
- Passou do limite: corte o detalhe dos itens antes de cortar itens. Citação longa se reduz ao trecho decisivo, copiado literalmente, nunca reescrito.
- `duracao_s` segue a faixa pedida acima: quem estende é o sistema, 2 segundos mais a leitura a {ritmo.palavras_por_minuto} palavras por minuto, até {ritmo.tempo_maximo_seg} segundos. Deixe esse espaço livre antes da cena seguinte."""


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
# Sem o campo principal, o card mostra o `texto` no lugar dele.
_TEXTO_NO_LUGAR_DE = {"destaque_numerico": "numero", "fonte_referencia": "fonte"}


def palavras_na_tela(cena: dict) -> int:
    """Quantas palavras o espectador tem para ler no card desta cena."""
    tipo = str(cena.get("tipo") or "")
    textos = [cena.get(campo) for campo in _CAMPOS_NA_TELA.get(tipo, _CAMPOS_COMUNS)]
    if tipo in _TEXTO_NO_LUGAR_DE and cena.get(_TEXTO_NO_LUGAR_DE[tipo]) is None:
        textos.append(cena.get("texto"))
    if tipo in _LISTAS_NA_TELA:
        lista, campos = _LISTAS_NA_TELA[tipo]
        itens = [item for item in cena.get(lista) or [] if isinstance(item, dict)]
        textos += [item.get(campo) for item in itens[:_ITENS_NA_TELA] for campo in campos]
    return sum(len(str(texto).split()) for texto in textos if texto is not None)


def tempo_de_leitura(cena: dict, ritmo: RitmoDeLeitura = RITMO_PADRAO) -> float:
    """O tempo de achar o card e ler o texto dele, até o máximo do canal."""
    leitura = palavras_na_tela(cena) * 60 / ritmo.palavras_por_minuto
    return round(min(ritmo.tempo_maximo_seg, SEGUNDOS_PARA_ACHAR_O_CARD + leitura), 2)


def dar_tempo_de_leitura(
    cenas: list[dict],
    transcricao: list,
    ritmo: RitmoDeLeitura = RITMO_PADRAO,
    vizinhas: Sequence[dict] = (),
) -> list[dict]:
    """As cenas com o fim no tempo de ler; o início, que é da fala, não muda.

    A IA pode segurar a cena mais do que a leitura pede, até o máximo do canal. A duração
    que ela manda e a que a leitura acrescenta param no mesmo lugar: um respiro antes da
    cena seguinte e no fim da fala do corte. `vizinhas` são cenas que só limitam (as manuais
    do plano). A cena manual fica como o operador a deixou (RN-39).
    """
    fim_da_fala = _fim_da_fala(transcricao)
    if not fim_da_fala:
        return list(cenas)
    todas = [*cenas, *vizinhas]
    inicios = [normalizar_cena_remotion(cena)["inicio"] for cena in todas]
    prontas = []
    for indice, cena in enumerate(cenas):
        if cena.get("manual") is True or cena.get("tipo") in _TEM_TEMPO_PROPRIO:
            prontas.append(cena)
            continue
        depois = [i for n, i in enumerate(inicios) if n != indice and i >= inicios[indice]]
        seguinte = min(depois, default=float("inf"))
        limite = min(seguinte - RESPIRO_ENTRE_CENAS_SEG, fim_da_fala)
        prontas.append(_no_tempo(cena, limite, ritmo))
    return prontas


def _no_tempo(cena: dict, limite: float, ritmo: RitmoDeLeitura) -> dict:
    tempos = normalizar_cena_remotion(cena)
    inicio, fim_da_ia = tempos["inicio"], tempos["fim"]
    desejado = max(fim_da_ia, inicio + tempo_de_leitura(cena, ritmo))
    desejado = min(desejado, inicio + ritmo.tempo_maximo_seg)
    # Sem espaço, a cena não vira um piscar: fica o mínimo, ou o que a IA deu se for menos.
    minimo = min(fim_da_ia, inicio + SEGUNDOS_MINIMOS_DA_CENA)
    fim = round(min(desejado, max(limite, minimo)), 2)
    return cena if fim == round(fim_da_ia, 2) else _com_o_fim(cena, fim)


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
