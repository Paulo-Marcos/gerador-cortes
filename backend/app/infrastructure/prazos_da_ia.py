"""Quanto esperar por uma chamada de IA: pelo tamanho do prompt e pela etapa (#578)."""

from __future__ import annotations

# Folga de timeout por tamanho de prompt.
#
# O timeout era FIXO para prompts que vão de 3k (sentimento) a 389k chars
# (cortador). Medição de 29/08 no prompt real de `trechos-expert` (19.870
# chars): 137,8s de relógio com a máquina ociosa — 105,1s de API e 32,7s de
# overhead do CLI. O teto era 300s, ou seja, 2,2x o tempo ocioso. Como render
# concorrente e acúmulo térmico já custam +50% ou mais (E-023), a margem sumia
# e a chamada morria por timeout mesmo sendo saudável: no histórico o p90 de
# `trechos-expert` (605s) esta ACIMA do teto de 300s.
#
# `_SEG_POR_MIL_CHARS` sai dessa medição com folga de ~3x: 20k chars pedem
# ~450s. O teto evita que um prompt gigante deixe uma trava real pendurada
# por tempo indefinido.
_SEG_POR_MIL_CHARS = 7.5
_TETO_TIMEOUT_SEG = 1800.0

# O teto de cada etapa. Só `trechos-expert` tem medida (acima); os outros são escolha,
# folgada de propósito, pelo que a etapa lê e escreve. A análise da live fica com o teto
# geral, e etapa fora da lista também: prazo curto por engano mata chamada saudável.
_NOTA = 180.0  # comentários de uma live → uma nota e três destaques
_TEXTO_CURTO = 600.0  # uma frase, um post, uma cena, o prompt de uma imagem
_CORTE_INTEIRO = 900.0  # lê a transcrição de um corte e devolve uma lista
_LIVE_INTEIRA = 1500.0  # lê a transcrição da live e devolve uma lista curta (RN-75, RN-93)
_TETO_POR_ETAPA: dict[str, float] = {
    "sentimento-ranking": _NOTA,
    "ajuste-de-cena": _TEXTO_CURTO,
    "capa-short-imagem-expert": _TEXTO_CURTO,
    "capa-tiktok-expert": _TEXTO_CURTO,
    "capa-tiktok-imagem-expert": _TEXTO_CURTO,
    "gancho-short-expert": _TEXTO_CURTO,
    "metadados-short-expert": _TEXTO_CURTO,
    "novidades": _TEXTO_CURTO,
    "padroes-thumbnail": _TEXTO_CURTO,
    "assuntos-expert": _LIVE_INTEIRA,
    "resumo-da-live-expert": _LIVE_INTEIRA,
    "avaliador-bruto": _CORTE_INTEIRO,
    "cenas-expert": _CORTE_INTEIRO,
    "metadados-expert": _CORTE_INTEIRO,
    "shorts-expert": _CORTE_INTEIRO,
    "thumbnail-prompt-expert": _CORTE_INTEIRO,
    "trechos-expert": _CORTE_INTEIRO,
}


def _timeout_para_prompt(prompt: str, base: float, teto: float = _TETO_TIMEOUT_SEG) -> float:
    """Timeout proporcional ao tamanho do prompt, nunca abaixo do configurado."""
    proporcional = base + (len(prompt) / 1000.0) * _SEG_POR_MIL_CHARS
    return min(max(base, proporcional), max(base, teto), _TETO_TIMEOUT_SEG)


def prazo_da_chamada(
    prompt: str, *, etapa: str | None, pedido: float | None, padrao: float
) -> float:
    """O prazo de uma tentativa.

    `pedido` é o timeout da skill, que o operador edita por canal: ele vale mesmo acima
    do teto da etapa. Sem ele, o padrão da instalação se limita ao teto.
    """
    teto = _TETO_POR_ETAPA.get(etapa or "", _TETO_TIMEOUT_SEG)
    base = pedido if pedido is not None else min(padrao, teto)
    return _timeout_para_prompt(prompt, base, teto)
