"""Quando a fila cresce demais, publica mais por dia até ela voltar à meta (RN-84).

O ritmo da RN-29 é fixo e o item novo entra sempre depois do último: com muito
corte pronto, a fila só alonga, o conteúdo chega velho e, no TikTok, o que passa
de 10 dias fica sem data. Aqui a fila tem uma META em dias. Enquanto ela cabe na
meta, nada muda. Quando passa:

  - o **ritmo** sobe só o necessário: parte de fila ÷ meta e vai ao menor que dá
    data a todos dentro da meta, nunca abaixo do normal nem acima do máximo do
    destino. Não há estado guardado: a conta se refaz a cada
    agenda, então a fila que encolheu volta ao ritmo normal sozinha;
  - os itens novos ocupam os PRÓXIMOS dias, até o ritmo de cada um: primeiro as
    horas normais que sobraram, depois **horas extras** dentro da janela forte do
    público, no meio do maior espaço vazio. O que já está marcado não se mexe.

Publicar mais não promete mais alcance (as fontes não mostram isso): o motivo é o
vídeo não envelhecer na fila, e por isso o ritmo volta assim que ela encolhe.

Puro como o `escalonamento`: quem chama traz o relógio e os horários ocupados.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from math import ceil

from app.domain.publicacao.agendamento import (
    MARGEM_MINIMA,
    PASSO_DO_MINUTO_TIKTOK,
    Agendamento,
)
from app.domain.publicacao.escalonamento import (
    DIAS_A_PERCORRER,
    HORAS_DO_DIA,
    FaixaDoPublico,
    Intensidade,
    ParametrosDoDestino,
    Vaga,
    candidatos_do_dia,
    completar_sem_data,
)

# As duas filas do TikTok saem na mesma conta: um extra de uma fica longe dos
# posts E das horas normais da outra, que ela ainda pode vir a usar.
FILA_NA_MESMA_CONTA = {"tiktok": "tiktok_horizontal", "tiktok_horizontal": "tiktok"}
DISTANCIA_ENTRE_FILAS = timedelta(minutes=30)

# Dia sem hora forte na referência do canal: o fim da tarde e a noite, sem a última
# hora. A referência do canal sempre vence (docs/dominio/fontes-do-ritmo.md).
JANELA_DOS_EXTRAS = (16, 23)

DIAS_CURTOS = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")


@dataclass(frozen=True)
class FilaVizinha:
    """A outra fila da mesma conta: o que ela já marcou e as horas que são dela."""

    ocupados: Sequence[datetime] = ()
    parametros: ParametrosDoDestino | None = None


SEM_VIZINHA = FilaVizinha()


def ritmo_normal(parametros: ParametrosDoDestino) -> int:
    """Quantos por dia o destino publica sem fila grande.

    >>> ritmo_normal(ParametrosDoDestino(("16:00", "19:00"), 1, 3, 180))
    2
    """
    return min(parametros.teto_por_dia, len(parametros.blocos) * parametros.itens_por_bloco)


def ritmo_para(total: int, parametros: ParametrosDoDestino) -> int:
    """`total` itens divididos pela meta, entre o normal e o máximo: o ponto de partida.

    >>> from app.domain.publicacao.escalonamento import RitmoDaFila
    >>> p = ParametrosDoDestino(("16:00", "19:00", "22:00"), 1, 3, 180, fila=RitmoDaFila(5, 5, 60))
    >>> [ritmo_para(total, p) for total in (15, 16, 21, 60)]
    [3, 4, 5, 5]
    """
    normal = ritmo_normal(parametros)
    if parametros.fila is None:
        return normal
    preciso = ceil(total / parametros.fila.meta_dias)
    return max(normal, min(preciso, parametros.fila.maximo_por_dia))


def cabe_na_meta(fim: datetime | None, parametros: ParametrosDoDestino, *, agora: datetime) -> bool:
    """O último item da fila sai dentro dos dias da meta? Desligado, cabe sempre.

    Hoje só conta se ainda tem uma hora normal pela frente: às 23h, a meta de
    cinco dias começa amanhã.
    """
    if parametros.fila is None or fim is None:
        return True
    faltam = parametros.fila.meta_dias
    dia = agora.date()
    for _ in range(DIAS_A_PERCORRER):
        if _tem_hora_pela_frente(dia, parametros, agora):
            faltam -= 1
            if faltam == 0:
                return fim.astimezone(agora.tzinfo).date() <= dia
        dia += timedelta(days=1)
    return True


def _tem_hora_pela_frente(dia: date, parametros: ParametrosDoDestino, agora: datetime) -> bool:
    if dia.weekday() not in parametros.dias_ativos:
        return False
    horas = candidatos_do_dia(dia, parametros, agora.tzinfo)
    return any(hora > agora + MARGEM_MINIMA for hora in horas)


@dataclass(frozen=True)
class FilaAcelerada:
    """As vagas dos itens novos e o ritmo que as produziu."""

    ritmo: int
    vagas: list[Vaga]

    def rende(self) -> tuple[int, float]:
        """Quantos têm data e, no empate, quem termina antes."""
        horas = [vaga.agendamento.quando for vaga in self.vagas if vaga.agendamento]
        return len(horas), -max(horas).timestamp() if horas else 0


def distribuir_fila_grande(
    quantidade: int,
    parametros: ParametrosDoDestino,
    faixas: Sequence[FaixaDoPublico],
    *,
    agora: datetime,
    ocupados: Sequence[datetime],
    vizinha: FilaVizinha = SEM_VIZINHA,
    horizonte_dias: int | None = None,
) -> FilaAcelerada:
    """Põe os itens novos nas vagas dos próximos dias, no menor ritmo que resolve.

    A divisão da fila pela meta não vê o horizonte da plataforma, os dias parados
    nem o que resta de hoje; por isso o ritmo sobe de um em um enquanto sobrar item
    sem data ou fora da meta. Se nem o máximo resolve, vale o que rende mais.

    `ocupados` são os horários deste destino desde ontem: os de hoje que já
    saíram contam no ritmo do dia, mas só os futuros contam na fila.
    """
    a_frente = sum(1 for instante in ocupados if instante > agora)
    partida = ritmo_para(a_frente + quantidade, parametros)
    maximo = max(partida, parametros.fila.maximo_por_dia if parametros.fila else partida)
    por_dia = Counter(instante.astimezone(agora.tzinfo).date() for instante in ocupados)
    mais_cheio = max(por_dia.values(), default=0)
    tentativas: list[FilaAcelerada] = []
    for ritmo in range(partida, maximo + 1):
        vagas = _preencher(
            quantidade,
            ritmo,
            _Dia(agora.date(), parametros, faixas, vizinha, agora + MARGEM_MINIMA, None),
            ocupados,
            horizonte_dias,
        )
        # Abaixo do dia mais cheio, dois degraus podem empatar só porque os dias já têm
        # mais posts que os dois; acima dele, o empate diz que não há mais hora livre.
        if ritmo > mais_cheio and tentativas and vagas == tentativas[-1].vagas:
            break
        tentativas.append(FilaAcelerada(ritmo, vagas))
        fim = vagas[-1].agendamento if vagas else None
        if fim is not None and cabe_na_meta(fim.quando, parametros, agora=agora):
            break
    return max(tentativas, key=FilaAcelerada.rende)


def _preencher(
    quantidade: int,
    ritmo: int,
    primeiro: _Dia,
    ocupados: Sequence[datetime],
    horizonte_dias: int | None,
) -> list[Vaga]:
    agora = primeiro.depois_de - MARGEM_MINIMA
    fim = agora + timedelta(days=horizonte_dias) if horizonte_dias else None
    marcados = [instante.astimezone(agora.tzinfo) for instante in ocupados]

    vagas: list[Vaga] = []
    dia = primeiro.dia
    for _ in range(DIAS_A_PERCORRER):
        if len(vagas) >= quantidade or (fim is not None and dia > fim.date()):
            break
        if dia.weekday() in primeiro.parametros.dias_ativos:
            livres = ritmo - sum(1 for instante in marcados if instante.date() == dia)
            novos = _horas_novas(
                min(livres, quantidade - len(vagas)),
                replace(primeiro, dia=dia, ate=fim),
                marcados,
            )
            marcados += novos
            vagas += [Vaga(len(vagas) + n, Agendamento(hora)) for n, hora in enumerate(novos)]
        dia += timedelta(days=1)
    return completar_sem_data(vagas, quantidade, horizonte_dias)


def ritmo_possivel(
    ritmo: int,
    parametros: ParametrosDoDestino,
    faixas: Sequence[FaixaDoPublico],
    *,
    agora: datetime,
    vizinha: FilaVizinha = SEM_VIZINHA,
) -> int:
    """Quanto do ritmo pedido cabe de verdade no melhor dia da semana, ainda vazio.

    Com blocos a cada 90 min e extras a 60, não sobra hora no meio: a fila é grande
    e o ritmo não sobe. A tela precisa dizer isso, e não prometer o que não vem.
    """
    amanha = agora.date() + timedelta(days=1)
    dias = [amanha + timedelta(days=n) for n in range(len(DIAS_CURTOS))]
    cabem = [
        len(_horas_novas(ritmo, _Dia(dia, parametros, faixas, vizinha, agora, None), []))
        for dia in dias
        if dia.weekday() in parametros.dias_ativos
    ]
    return max(ritmo_normal(parametros), *cabem)


@dataclass(frozen=True)
class _Dia:
    """Um dia da agenda e o que limita as horas dele."""

    dia: date
    parametros: ParametrosDoDestino
    faixas: Sequence[FaixaDoPublico]
    vizinha: FilaVizinha
    depois_de: datetime
    ate: datetime | None

    def aceita(self, hora: datetime) -> bool:
        return hora > self.depois_de and (self.ate is None or hora <= self.ate)

    def normais(self) -> list[datetime]:
        horas = candidatos_do_dia(self.dia, self.parametros, self.depois_de.tzinfo)
        # O bloco que atravessa a meia-noite entraria no dia seguinte, talvez parado.
        return [hora for hora in horas if self.aceita(hora) and hora.date() == self.dia]

    def da_vizinha(self) -> list[datetime]:
        horas = [hora.astimezone(self.depois_de.tzinfo) for hora in self.vizinha.ocupados]
        if self.vizinha.parametros is not None:
            horas += candidatos_do_dia(self.dia, self.vizinha.parametros, self.depois_de.tzinfo)
        return horas

    def janela_forte(self) -> list[datetime]:
        """De cinco em cinco minutos, o que é forte neste dia; sem referência, tarde/noite."""
        horas = [
            hora
            for faixa in self.faixas
            if faixa.dia == self.dia.weekday() and faixa.intensidade is Intensidade.FORTE
            for hora in range(faixa.inicio, faixa.fim)
        ] or range(*JANELA_DOS_EXTRAS)
        meia_noite = datetime.combine(self.dia, time(0), tzinfo=self.depois_de.tzinfo)
        return [
            meia_noite + timedelta(hours=hora, minutes=minuto)
            for hora in sorted(set(horas))
            if hora < HORAS_DO_DIA
            for minuto in range(0, 60, PASSO_DO_MINUTO_TIKTOK)
        ]


def _horas_novas(quantas: int, dia: _Dia, marcados: Sequence[datetime]) -> list[datetime]:
    """Até `quantas` horas livres neste dia, em ordem: as normais antes das extras."""
    ritmo = dia.parametros.fila
    if quantas <= 0 or ritmo is None:
        return []
    extra = timedelta(minutes=ritmo.intervalo_extra_min)
    entre_normais = min(extra, timedelta(minutes=dia.parametros.intervalo_minimo_min))
    novas: list[datetime] = []
    for hora in dia.normais():
        if len(novas) < quantas and _distancia(hora, [*marcados, *novas]) >= entre_normais:
            novas.append(hora)
    while len(novas) < quantas:
        hora_extra = _melhor_extra(dia, [*marcados, *novas], extra)
        if hora_extra is None:
            break
        novas.append(hora_extra)
    return sorted(novas)


def _melhor_extra(dia: _Dia, proprios: list[datetime], minimo: timedelta) -> datetime | None:
    """A hora no maior espaço vazio da fila, o mais longe possível dos outros posts."""
    vizinhos = dia.da_vizinha()
    janela = dia.janela_forte()
    bordas = [*proprios, janela[0], janela[-1]]
    livres = [
        hora
        for hora in janela
        if dia.aceita(hora)
        and _distancia(hora, proprios) >= minimo
        and _distancia(hora, vizinhos) >= DISTANCIA_ENTRE_FILAS
    ]

    def folga(hora: datetime) -> tuple[timedelta, timedelta, float]:
        antes = max(borda for borda in bordas if borda <= hora)
        depois = min(borda for borda in bordas if borda >= hora)
        return depois - antes, _distancia(hora, proprios + vizinhos), -hora.timestamp()

    return max(livres, key=folga, default=None)


def _distancia(hora: datetime, outras: Sequence[datetime]) -> timedelta:
    return min((abs(hora - outra) for outra in outras), default=timedelta.max)


@dataclass(frozen=True)
class SituacaoDaFila:
    """O retrato da fila de um destino, contando os itens que estão entrando."""

    na_fila: int
    ate: datetime | None
    ritmo: int
    ritmo_normal: int
    meta_dias: int | None
    """`None` com o controle da fila desligado."""
    passa_da_meta: bool
    sem_data: int
    horizonte_dias: int | None = None
    sem_espaco: bool = False
    """A fila pede mais por dia, mas não há hora extra que caiba (`ritmo_possivel`)."""
    so_marcados: bool = False
    """Nada entrando: o ritmo maior é o de quem ainda vai entrar, não o destes."""

    @property
    def grande(self) -> bool:
        return self.ritmo > self.ritmo_normal


def frase_da_fila(situacao: SituacaoDaFila) -> str:
    """O que a tela diz da fila, em uma linha: aumento nenhum é silencioso (RN-84).

    >>> fim = datetime(2030, 1, 12, 22, 0)
    >>> frase_da_fila(SituacaoDaFila(30, fim, 5, 3, 5, True, 0))
    '30 na fila, até sáb 12/01. Fila grande: até 5 por dia até voltar ao normal (3 por dia). Nem assim cabe na meta de 5 dias.'
    >>> frase_da_fila(SituacaoDaFila(4, fim, 3, 3, 5, False, 0))
    '4 na fila, até sáb 12/01, no ritmo normal de 3 por dia.'
    >>> frase_da_fila(SituacaoDaFila(0, None, 3, 3, 5, False, 0))
    'Fila vazia.'
    """
    if situacao.na_fila == 0 or situacao.ate is None:
        return "Fila vazia." if not situacao.sem_data else _sem_data(situacao)
    dia = f"{DIAS_CURTOS[situacao.ate.weekday()]} {situacao.ate:%d/%m}"
    inicio = f"{situacao.na_fila} na fila, até {dia}"
    if situacao.sem_espaco:
        frase = (
            f"{inicio}. Fila grande, mas não há espaço para horários extras: "
            f"segue em {situacao.ritmo_normal} por dia."
        )
    elif not situacao.grande:
        frase = f"{inicio}, no ritmo normal de {situacao.ritmo_normal} por dia."
    elif situacao.so_marcados:
        frase = (
            f"{inicio}. Fila grande: o que entrar agora ocupa os próximos dias, até "
            f"{situacao.ritmo} por dia (o normal é {situacao.ritmo_normal}). "
            "O que já está marcado não muda."
        )
    else:
        frase = (
            f"{inicio}. Fila grande: até {situacao.ritmo} por dia até voltar ao normal "
            f"({situacao.ritmo_normal} por dia)."
        )
        if situacao.passa_da_meta:
            frase += f" Nem assim cabe na meta de {situacao.meta_dias} dias."
    return f"{frase} {_sem_data(situacao)}".strip()


def _sem_data(situacao: SituacaoDaFila) -> str:
    if not situacao.sem_data:
        return ""
    ficam = "1 fica" if situacao.sem_data == 1 else f"{situacao.sem_data} ficam"
    return f"{ficam} sem data: não cabe nos {situacao.horizonte_dias} dias da plataforma."
