"""Conferência da legenda: o TEXTO queimado no short contra a VOZ do arquivo (RN-58).

Compara o instante de cada palavra da legenda com o instante em que a mesma palavra é
ouvida no MP4 pronto. Não diz nada sobre a boca e a imagem: isso é a sincronia do vídeo.

Módulo puro: recebe as duas listas de palavras e devolve o veredito.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from enum import StrEnum
from itertools import groupby
from statistics import median

from app.domain.short.transcricao_fiel import Palavra

# Fica entre o que o render certo ainda deixa e o que os defeitos produzem. Medido num
# bruto sintético: até 60 ms com o tempo certo, de 300 a 535 ms com os defeitos. O ASR
# também erra a borda de cada palavra: simulando erro de 160 ms, 200 ms acha todos os
# shorts que estão 300 ms fora do começo ao fim. O alarme falso cresce com o tamanho do
# short: cerca de 2% com 60 palavras, 5% com 100 e 9% com 180.
LIMIAR_MS = 200

# Uma palavra mal ouvida não é legenda fora: decide a mediana de sete vizinhas, e só
# vale a partir de sete seguidas.
_JANELA = 7
_CORRIDA_MINIMA = 7

_LETRAS_PARA_CASAR_SOZINHA = 4

# Abaixo disto o silêncio da medida não prova nada.
_CASADAS_MINIMAS = 8
_FRACAO_MINIMA = 0.5
_FRACAO_MINIMA_POR_TERCO = 1 / 3

# A partir de quanto a distância entre o começo e o fim do trecho fora é "cresce".
_CRESCIMENTO_MS = 100
_FRACAO_DO_SHORT_INTEIRO = 0.8


class Situacao(StrEnum):
    SINCRONIZADA = "sincronizada"
    FORA = "fora"
    SEM_MEDIDA = "sem_medida"


class Padrao(StrEnum):
    """Como o desvio se comporta ao longo do short."""

    CONSTANTE = "constante"
    CRESCE = "cresce"
    TRECHO = "trecho"


class Motivo(StrEnum):
    """Por que não deu para medir."""

    SEM_LEGENDA = "sem_legenda"
    SEM_REFERENCIA = "sem_referencia"
    SEM_ARQUIVO = "sem_arquivo"
    TRANSCRICAO_DESLIGADA = "transcricao_desligada"
    TRANSCRICAO_NAO_INSTALADA = "transcricao_nao_instalada"
    TRANSCRICAO_FALHOU = "transcricao_falhou"
    SEM_FALA = "sem_fala"
    POUCAS_PALAVRAS = "poucas_palavras"


@dataclass(frozen=True)
class Veredito:
    """`desvio_ms` positivo: a legenda aparece ANTES da voz."""

    situacao: Situacao
    motivo: Motivo | None = None
    desvio_ms: int = 0
    padrao: Padrao | None = None
    comeca_em_seg: float = 0.0
    palavras_casadas: int = 0
    palavras_da_legenda: int = 0


@dataclass(frozen=True)
class _Casada:
    indice: int
    na_legenda_seg: float
    desvio_ms: float


def palavras_das_captions(captions: list[dict]) -> list[Palavra]:
    """Os tokens que foram ao render, de volta a palavras em segundos.

    >>> palavras_das_captions([{"text": " mundo", "startMs": 1500, "endMs": 1900}])
    [Palavra(texto='mundo', inicio_seg=1.5, fim_seg=1.9)]
    """
    return [Palavra(c["text"].strip(), c["startMs"] / 1000, c["endMs"] / 1000) for c in captions]


def conferir(legenda: list[Palavra], ouvidas: list[Palavra]) -> Veredito:
    """O veredito da legenda, ou o motivo de não haver um."""
    if not legenda:
        return Veredito(Situacao.SEM_MEDIDA, Motivo.SEM_LEGENDA)
    if not ouvidas:
        return Veredito(Situacao.SEM_MEDIDA, Motivo.SEM_FALA, palavras_da_legenda=len(legenda))

    casadas = _casar(legenda, ouvidas)
    if not _da_para_medir(casadas, len(legenda)):
        return Veredito(
            Situacao.SEM_MEDIDA,
            Motivo.POUCAS_PALAVRAS,
            palavras_casadas=len(casadas),
            palavras_da_legenda=len(legenda),
        )
    return _classificar(casadas, len(legenda))


def _casar(legenda: list[Palavra], ouvidas: list[Palavra]) -> list[_Casada]:
    """As palavras iguais, na mesma ordem, dos dois lados.

    Palavra curta sozinha ("que", "e") casa com qualquer outra igual por perto; só
    conta dentro de uma sequência de duas ou mais.
    """
    textos = [_normalizar(p.texto) for p in legenda]
    blocos = SequenceMatcher(
        None, textos, [_normalizar(p.texto) for p in ouvidas], autojunk=False
    ).get_matching_blocks()
    casadas = []
    for bloco in blocos:
        if bloco.size == 1 and len(textos[bloco.a]) < _LETRAS_PARA_CASAR_SOZINHA:
            continue
        for passo in range(bloco.size):
            na_legenda = legenda[bloco.a + passo].inicio_seg
            desvio = (ouvidas[bloco.b + passo].inicio_seg - na_legenda) * 1000
            casadas.append(_Casada(bloco.a + passo, na_legenda, desvio))
    return casadas


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto.lower())
    return "".join(letra for letra in sem_acento if letra.isalnum())


def _da_para_medir(casadas: list[_Casada], total: int) -> bool:
    """Palavras bastantes, e em todo o short: metade casada só no começo não diz
    nada sobre o fim, que é onde o desvio que cresce aparece."""
    if len(casadas) < max(_CASADAS_MINIMAS, total * _FRACAO_MINIMA):
        return False
    cortes = [round(total * terco / 3) for terco in range(4)]
    return all(
        sum(inicio <= c.indice < fim for c in casadas) >= (fim - inicio) * _FRACAO_MINIMA_POR_TERCO
        for inicio, fim in zip(cortes, cortes[1:], strict=False)
    )


def _classificar(casadas: list[_Casada], total: int) -> Veredito:
    alisados = _mediana_movel([c.desvio_ms for c in casadas])
    fora = _corridas_fora(alisados)
    if not fora:
        return Veredito(
            Situacao.SINCRONIZADA,
            desvio_ms=round(median(alisados)),
            palavras_casadas=len(casadas),
            palavras_da_legenda=total,
        )
    primeira, ultima = fora[0], fora[-1]
    return Veredito(
        Situacao.FORA,
        desvio_ms=round(max((alisados[i] for i in fora), key=abs)),
        padrao=_padrao(alisados[primeira : ultima + 1], len(fora) / len(casadas)),
        comeca_em_seg=round(casadas[primeira].na_legenda_seg, 1),
        palavras_casadas=len(casadas),
        palavras_da_legenda=total,
    )


def _mediana_movel(valores: list[float]) -> list[float]:
    metade = _JANELA // 2
    return [median(valores[max(0, i - metade) : i + metade + 1]) for i in range(len(valores))]


def _corridas_fora(alisados: list[float]) -> list[int]:
    """Os índices além do limiar, só das sequências longas o bastante para valer."""
    indices: list[int] = []
    for passou, grupo in groupby(range(len(alisados)), key=lambda i: abs(alisados[i]) > LIMIAR_MS):
        corrida = list(grupo)
        if passou and len(corrida) >= _CORRIDA_MINIMA:
            indices += corrida
    return indices


def _padrao(trecho_fora: list[float], fracao_do_short: float) -> Padrao:
    ponta = max(1, len(trecho_fora) // 4)
    comeco, fim = median(trecho_fora[:ponta]), median(trecho_fora[-ponta:])
    if abs(fim) - abs(comeco) > _CRESCIMENTO_MS:
        return Padrao.CRESCE
    if fracao_do_short >= _FRACAO_DO_SHORT_INTEIRO:
        return Padrao.CONSTANTE
    return Padrao.TRECHO
