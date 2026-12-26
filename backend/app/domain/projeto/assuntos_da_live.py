"""RN-75: em que assuntos a live se divide.

A IA diz só em que bloco cada assunto COMEÇA; o fim é o começo do próximo. Assim não há
como dois assuntos se cruzarem, sobrar um buraco entre eles ou um passar do fim da live.
O intervalo em que ninguém fala é achado aqui, pela transcrição, e a IA não opina sobre ele.

Puro: sem banco e sem I/O.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace

from app.domain.compartilhado.erros import ServicoExternoFalhou
from app.domain.compartilhado.time_convert import seg_to_hms_short
from app.domain.projeto.transcricao_utils import limpar_e_ordenar_transcricao

BLOCO_SEG = 25.0
# Pausa menor que isto é respiração da conversa; maior é abertura, intervalo ou música.
SEM_FALA_MIN_SEG = 120.0
# Menos fala que isto é um comentário de passagem, não um assunto.
ASSUNTO_MIN_SEG = 60.0
TITULO_SEM_FALA = "Sem fala"
TAMANHO_DO_TITULO = 80
_TAMANHO_DO_RESUMO = 400

# "[música]", "[aplausos]": a legenda marca o som, mas ninguém falou.
_SO_MARCA_DE_SOM = re.compile(r"(\s*\[[^\]]*\]\s*)+")


@dataclass(frozen=True)
class Bloco:
    numero: int
    inicio_seg: float
    fim_seg: float
    texto: str

    @property
    def linha(self) -> str:
        """O bloco como a IA o lê."""
        return f"[{self.numero}] ({seg_to_hms_short(self.inicio_seg)}) {self.texto}"


@dataclass(frozen=True)
class Comeco:
    """Um assunto como a IA o devolve: onde começa, e do que trata."""

    bloco: int
    titulo: str
    resumo: str
    tema: str


@dataclass(frozen=True)
class Assunto:
    inicio_seg: float
    fim_seg: float
    titulo: str
    resumo: str = ""
    tema: str = ""
    sem_fala: bool = False


def agrupar_em_blocos(transcricao: list[dict]) -> list[Bloco]:
    """A fala em blocos de uns 25 s. Nenhum bloco atravessa um intervalo sem fala."""
    grupos: list[list[dict]] = []
    for linha in limpar_e_ordenar_transcricao(transcricao):
        if _SO_MARCA_DE_SOM.fullmatch(linha["texto"]):
            continue
        cabe = (
            grupos
            and linha["start"] - grupos[-1][0]["start"] < BLOCO_SEG
            and linha["start"] - grupos[-1][-1]["end"] < SEM_FALA_MIN_SEG
        )
        if cabe:
            grupos[-1].append(linha)
        else:
            grupos.append([linha])
    return [
        Bloco(i, g[0]["start"], g[-1]["end"], " ".join(linha["texto"] for linha in g))
        for i, g in enumerate(grupos)
    ]


def repartir(blocos: Sequence[Bloco], limite_de_caracteres: int) -> list[list[Bloco]]:
    """Os blocos em partes seguidas que cabem numa chamada; quase toda live é uma parte só."""
    partes: list[list[Bloco]] = []
    tamanho = 0
    for bloco in blocos:
        peso = len(bloco.linha) + 1
        if not partes or tamanho + peso > limite_de_caracteres:
            partes.append([])
            tamanho = 0
        partes[-1].append(bloco)
        tamanho += peso
    return partes


def ler_resposta(resposta: dict, parte: Sequence[Bloco], *, ha_anterior: bool) -> list[Comeco]:
    """Os começos que a IA achou nesta parte, em ordem, ou `ServicoExternoFalhou`.

    `ha_anterior`: a parte segue outra. Se a IA diz que ela abre no mesmo assunto, esse
    começo não conta: o assunto já começou na parte de trás.
    """
    primeiro, ultimo = parte[0].numero, parte[-1].numero
    if _inteiro(resposta.get("ultimo_bloco")) != ultimo:
        raise ServicoExternoFalhou("A IA não leu a live até o fim ao separar os assuntos.")
    itens = resposta.get("assuntos")
    if not isinstance(itens, list) or not all(isinstance(item, dict) for item in itens):
        raise ServicoExternoFalhou("A IA não devolveu a lista de assuntos.")
    por_bloco: dict[int, Comeco] = {}
    for comeco in map(_ler_comeco, itens):
        if not primeiro <= comeco.bloco <= ultimo:
            raise ServicoExternoFalhou("A IA pôs um assunto num ponto que não existe na live.")
        por_bloco.setdefault(comeco.bloco, comeco)
    comecos = [por_bloco[bloco] for bloco in sorted(por_bloco)]
    if ha_anterior and resposta.get("continua_o_anterior") is True:
        return [c for c in comecos if c.bloco != primeiro]
    if not comecos:
        raise ServicoExternoFalhou("A IA não achou nenhum assunto na live.")
    # Tudo pertence a algum assunto: o que vem antes do primeiro é dele.
    return [replace(comecos[0], bloco=primeiro), *comecos[1:]]


def _ler_comeco(item: dict) -> Comeco:
    bloco = _inteiro(item.get("bloco"))
    titulo = _texto(item.get("titulo"), TAMANHO_DO_TITULO)
    if bloco is None or not titulo:
        raise ServicoExternoFalhou("A IA devolveu um assunto sem título ou sem o começo.")
    return Comeco(
        bloco,
        titulo,
        _texto(item.get("resumo"), _TAMANHO_DO_RESUMO),
        _texto(item.get("tema_sugerido"), TAMANHO_DO_TITULO),
    )


def _inteiro(valor: object) -> int | None:
    if isinstance(valor, bool):
        return None
    try:
        return int(str(valor))
    except ValueError:
        return None


def _texto(valor: object, tamanho: int) -> str:
    texto = " ".join(valor.split()) if isinstance(valor, str) else ""
    return texto if len(texto) <= tamanho else f"{texto[: tamanho - 1].rstrip()}…"


def montar_o_mapa(
    comecos: Sequence[Comeco], blocos: Sequence[Bloco], duracao_seg: float
) -> list[Assunto]:
    """Os assuntos do 0:00 ao fim da live, sem buraco nem cruzamento."""
    fim_da_live = max(duracao_seg, blocos[-1].fim_seg)
    silencios = _intervalos_sem_fala(blocos, fim_da_live)
    # O bloco 0 começa na primeira fala; o que vem antes, sendo curto, é do assunto dele.
    inicios = [0.0, *(blocos[c.bloco].inicio_seg for c in comecos[1:])]
    fins = [*inicios[1:], fim_da_live]
    assuntos = [
        Assunto(inicio, fim, c.titulo, c.resumo, c.tema)
        for c, inicio, fim in zip(comecos, inicios, fins, strict=True)
    ]
    mapa: list[Assunto] = []
    for assunto in _juntar_os_minusculos(assuntos, silencios):
        mapa.extend(_separar_o_silencio(assunto, silencios))
    return _unir_silencios_vizinhos(mapa)


def _intervalos_sem_fala(blocos: Sequence[Bloco], fim: float) -> list[tuple[float, float]]:
    saidas = [0.0, *(b.fim_seg for b in blocos)]
    entradas = [*(b.inicio_seg for b in blocos), fim]
    return [
        (saida, entrada)
        for saida, entrada in zip(saidas, entradas, strict=True)
        if entrada - saida >= SEM_FALA_MIN_SEG
    ]


def _juntar_os_minusculos(
    assuntos: list[Assunto], silencios: list[tuple[float, float]]
) -> list[Assunto]:
    """O minúsculo vira parte do anterior; o primeiro, do seguinte."""
    juntos: list[Assunto] = []
    for assunto in assuntos:
        if juntos and _segundos_de_fala(assunto, silencios) < ASSUNTO_MIN_SEG:
            juntos[-1] = replace(juntos[-1], fim_seg=assunto.fim_seg)
        elif len(juntos) == 1 and _segundos_de_fala(juntos[0], silencios) < ASSUNTO_MIN_SEG:
            juntos[0] = replace(assunto, inicio_seg=juntos[0].inicio_seg)
        else:
            juntos.append(assunto)
    return juntos


def _segundos_de_fala(assunto: Assunto, silencios: list[tuple[float, float]]) -> float:
    calado = sum(
        max(0.0, min(fim, assunto.fim_seg) - max(inicio, assunto.inicio_seg))
        for inicio, fim in silencios
    )
    return assunto.fim_seg - assunto.inicio_seg - calado


def _separar_o_silencio(assunto: Assunto, silencios: list[tuple[float, float]]) -> list[Assunto]:
    """O assunto interrompido por um intervalo aparece antes e depois dele."""
    partes: list[Assunto] = []
    cursor = assunto.inicio_seg
    for inicio, fim in silencios:
        inicio, fim = max(inicio, assunto.inicio_seg), min(fim, assunto.fim_seg)
        if fim <= inicio:
            continue
        if inicio > cursor:
            partes.append(replace(assunto, inicio_seg=cursor, fim_seg=inicio))
        partes.append(Assunto(inicio, fim, TITULO_SEM_FALA, sem_fala=True))
        cursor = fim
    if cursor < assunto.fim_seg:
        partes.append(replace(assunto, inicio_seg=cursor))
    return partes


def _unir_silencios_vizinhos(mapa: list[Assunto]) -> list[Assunto]:
    unido: list[Assunto] = []
    for assunto in mapa:
        if unido and unido[-1].sem_fala and assunto.sem_fala:
            unido[-1] = replace(unido[-1], fim_seg=assunto.fim_seg)
        else:
            unido.append(assunto)
    return unido
