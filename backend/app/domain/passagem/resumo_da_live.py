"""O resumo de uma live: o que se pode pedir à IA e o que se aceita dela (RN-93).

A IA aponta falas pelo número, nunca um tempo: toda passagem começa e acaba em borda de
frase. O que não serve é recusado inteiro, com tudo o que está errado de uma vez.

Puro: sem banco e sem I/O.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Collection, Iterator, Sequence
from dataclasses import dataclass
from typing import Any

from app.domain.compartilhado.erros import PedidoInvalido, ServicoExternoFalhou
from app.domain.compartilhado.fala_da_live import Fala
from app.domain.compartilhado.time_convert import seg_to_hms_short
from app.domain.passagem.montagem import TAMANHO_DA_PERGUNTA, PapelDaPassagem
from app.domain.passagem.passagem_guardada import TAMANHO_DO_NOME_DO_TEMA, Intervalo

MENOR_DURACAO_MIN = 2
MAIOR_DURACAO_MIN = 60
# Quanto o total pode fugir do alvo: a IA escolhe falas inteiras, e não segundos.
_FOLGA_DO_ALVO = 0.2

# Os dois são o que o YouTube pede para aceitar os capítulos (RN-77).
PERGUNTAS_MIN = 3
PASSAGEM_MIN_SEG = 10.0

# Ninguém fala por este tempo: uma passagem não atravessa o intervalo.
PAUSA_LONGA_SEG = 30.0
# O trecho tirado menor que isto é respiro ou muleta do corte, e não assunto recusado.
TIRADO_CURTO_SEG = 5.0

_SEPARADOR = "--- aqui a live pula um pedaço: nenhuma passagem atravessa esta linha ---"


class RespostaRecusada(ServicoExternoFalhou):
    """A IA respondeu, mas o roteiro não serve. A mensagem volta para ela e vai para a tela."""


@dataclass(frozen=True)
class DuracaoAlvo:
    """De quantos a quantos minutos o resumo deve ter."""

    min_min: int
    max_min: int

    def __post_init__(self) -> None:
        if not MENOR_DURACAO_MIN <= self.min_min < self.max_min <= MAIOR_DURACAO_MIN:
            raise PedidoInvalido(
                f"A duração vai de {MENOR_DURACAO_MIN} a {MAIOR_DURACAO_MIN} minutos, "
                "e o máximo é maior que o mínimo."
            )

    def aceita(self, total_seg: float) -> bool:
        menor = self.min_min * 60 * (1 - _FOLGA_DO_ALVO)
        maior = self.max_min * 60 * (1 + _FOLGA_DO_ALVO)
        return menor <= total_seg <= maior


DURACAO_DE_FABRICA = DuracaoAlvo(8, 12)


@dataclass(frozen=True)
class Momento:
    """Uma passagem do resumo, no tempo da live."""

    inicio_seg: float
    fim_seg: float
    pergunta: str
    papel: PapelDaPassagem | None


@dataclass(frozen=True)
class _Trecho:
    """O que a IA apontou: a primeira e a última fala, e o que ela escreveu."""

    primeira: Fala
    ultima: Fala
    item: dict[str, Any]

    def __str__(self) -> str:
        """Pelo tempo, para quem lê na tela, e pelos números, para a IA corrigir."""
        comeco = seg_to_hms_short(self.primeira.inicio_seg)
        return f"passagem de {comeco} (falas {self.primeira.numero} a {self.ultima.numero})"


def tirar_as_recusadas(
    falas: Sequence[Fala], recusados: Collection[Intervalo], mantidos: Collection[Intervalo]
) -> list[Fala]:
    """As falas que o operador não recusou. Vale o meio da fala.

    O que outro corte vivo mantém não é recusado: juntar cortes risca o segundo, e a fala
    dele segue no primeiro.
    """
    return [fala for fala in falas if _dentro(fala, mantidos) or not _dentro(fala, recusados)]


def _dentro(fala: Fala, intervalos: Collection[Intervalo]) -> bool:
    meio = (fala.inicio_seg + fala.fim_seg) / 2
    return any(i.inicio_seg <= meio < i.fim_seg for i in intervalos)


def exigir_fala_para_o_alvo(falas: Sequence[Fala], alvo: DuracaoAlvo) -> None:
    """Recusa antes de gastar uma chamada que só pode dar errado."""
    minutos = sum(f.duracao_seg for f in falas) / 60
    if minutos < alvo.min_min:
        raise PedidoInvalido(
            f"Sobram só {minutos:.0f} min de fala nesta live, sem o que você riscou, e o "
            f"resumo pede pelo menos {alvo.min_min}. Escolha uma duração menor."
        )


def _emenda(anterior: Fala, seguinte: Fala) -> bool:
    return (
        seguinte.numero == anterior.numero + 1
        and seguinte.inicio_seg - anterior.fim_seg < PAUSA_LONGA_SEG
    )


def texto_das_falas(falas: Sequence[Fala]) -> str:
    """O que a IA lê, com uma linha onde a live pula."""
    linhas: list[str] = []
    for i, fala in enumerate(falas):
        if i and not _emenda(falas[i - 1], fala):
            linhas.append(_SEPARADOR)
        linhas.append(fala.linha)
    return "\n".join(linhas)


def repartir(falas: Sequence[Fala], limite_de_caracteres: int) -> list[list[Fala]]:
    """As falas em partes seguidas que cabem numa chamada; quase toda live é uma parte só."""
    partes: list[list[Fala]] = []
    tamanho = 0
    for fala in falas:
        # A linha do pulo entra na conta de todas: sobra folga, nunca falta.
        peso = len(fala.linha) + 1
        if not partes or tamanho + peso > limite_de_caracteres:
            partes.append([])
            tamanho = 0
        partes[-1].append(fala)
        tamanho += peso
    return partes


def ler_candidatas(resposta: dict, falas: Sequence[Fala]) -> list[Fala]:
    """Na live em partes: as falas que esta parte leva para a escolha final, em ordem."""
    trechos = _ler_trechos(resposta, falas, pode_vir_vazia=True)
    return [
        fala
        for fala in falas
        if any(t.primeira.numero <= fala.numero <= t.ultima.numero for t in trechos)
    ]


def ler_roteiro(resposta: dict, falas: Sequence[Fala], alvo: DuracaoAlvo) -> list[Momento]:
    """As passagens na ordem do vídeo, ou `RespostaRecusada` com tudo o que está errado."""
    trechos = _ler_trechos(resposta, falas)
    problemas: list[str] = []
    momentos = [_ler_momento(t, problemas) for t in trechos]
    _conferir_cruzamentos(trechos, problemas)
    perguntas = {m.pergunta.casefold() for m in momentos if m.pergunta}
    if len(perguntas) < PERGUNTAS_MIN:
        problemas.append(
            f"o roteiro tem {len(perguntas)} pergunta(s) diferente(s), e precisa de "
            f"{PERGUNTAS_MIN} ou mais"
        )
    total = sum(m.fim_seg - m.inicio_seg for m in momentos)
    if not alvo.aceita(total):
        problemas.append(
            f"o total dá {seg_to_hms_short(total)}, longe dos {alvo.min_min} a "
            f"{alvo.max_min} minutos pedidos"
        )
    if problemas:
        raise RespostaRecusada(f"O roteiro da IA não serve: {'; '.join(problemas)}.")
    return momentos


def _ler_trechos(
    resposta: dict, falas: Sequence[Fala], *, pode_vir_vazia: bool = False
) -> list[_Trecho]:
    if _inteiro(resposta.get("ultima_fala")) != falas[-1].numero:
        raise RespostaRecusada("A IA não leu a live até o fim.")
    itens = resposta.get("passagens")
    if not isinstance(itens, list) or not all(isinstance(i, dict) for i in itens):
        raise RespostaRecusada("A IA não devolveu a lista de passagens.")
    if not itens and not pode_vir_vazia:
        raise RespostaRecusada("A IA não devolveu a lista de passagens.")
    posicao = {fala.numero: i for i, fala in enumerate(falas)}
    trechos = []
    for item in itens:
        primeira, ultima = _inteiro(item.get("da_fala")), _inteiro(item.get("ate_fala"))
        if primeira is None or ultima is None or not {primeira, ultima} <= posicao.keys():
            raise RespostaRecusada("A IA apontou uma fala que não estava no pedido.")
        do_trecho = falas[posicao[primeira] : posicao[ultima] + 1]
        if not do_trecho:
            raise RespostaRecusada("A IA apontou uma passagem que acaba antes de começar.")
        trecho = _Trecho(do_trecho[0], do_trecho[-1], item)
        if not all(map(_emenda, do_trecho, do_trecho[1:])):
            raise RespostaRecusada(
                f"A {trecho} atravessa um pedaço que ficou de fora, ou um intervalo sem fala."
            )
        trechos.append(trecho)
    return trechos


def _ler_momento(trecho: _Trecho, problemas: list[str]) -> Momento:
    inicio, fim = trecho.primeira.inicio_seg, trecho.ultima.fim_seg
    if fim - inicio < PASSAGEM_MIN_SEG:
        problemas.append(f"a {trecho} tem menos de {PASSAGEM_MIN_SEG:.0f} segundos")
    bruta = trecho.item.get("pergunta")
    pergunta = " ".join(bruta.split()) if isinstance(bruta, str) else ""
    if len(pergunta) > TAMANHO_DA_PERGUNTA:
        problemas.append(f"a pergunta da {trecho} passa de {TAMANHO_DA_PERGUNTA} caracteres")
    papel = _ler_papel(trecho.item.get("papel"))
    if papel is None:
        problemas.append(f"a {trecho} veio sem um papel que exista")
    return Momento(inicio, fim, pergunta, papel)


def _ler_papel(valor: object) -> PapelDaPassagem | None:
    decomposto = unicodedata.normalize("NFD", valor) if isinstance(valor, str) else ""
    chave = "".join(c for c in decomposto if not unicodedata.combining(c)).strip().casefold()
    return PapelDaPassagem(chave) if chave in {p.value for p in PapelDaPassagem} else None


def _conferir_cruzamentos(trechos: Sequence[_Trecho], problemas: list[str]) -> None:
    na_live = sorted(trechos, key=lambda t: t.primeira.numero)
    for antes, depois in zip(na_live, na_live[1:], strict=False):
        if depois.primeira.numero <= antes.ultima.numero:
            problemas.append(f"a {antes} e a {depois} se cruzam")


def _inteiro(valor: object) -> int | None:
    if isinstance(valor, bool):
        return None
    try:
        return int(str(valor))
    except ValueError:
        return None


def nomes_do_tema(titulo_da_live: str, data_da_live: str) -> Iterator[str]:
    """Os nomes para o tema do resumo, do primeiro em diante: nenhum resumo troca outro."""
    titulo = " ".join(titulo_da_live.split()) or f"live {data_da_live}".strip()
    numero = 1
    while True:
        fim = f" ({numero})" if numero > 1 else ""
        cabe = TAMANHO_DO_NOME_DO_TEMA - len("Resumo: ") - len(fim)
        curto = titulo if len(titulo) <= cabe else f"{titulo[: cabe - 1].rstrip()}…"
        yield f"Resumo: {curto}{fim}"
        numero += 1
