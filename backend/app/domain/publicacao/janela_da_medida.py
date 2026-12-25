"""A janela de 28 dias em que cada vídeo do canal é medido (RN-65).

Um vídeo de um ano tem mais views que um de três dias sem ter ido melhor. Medidos
os dois na mesma idade, dá para comparar. Sem I/O.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

DIAS_DA_MEDIDA = 28

# A métrica que atravessa a mudança de agosto de 2026, quando `views` passou a contar
# desde o primeiro quadro: ela segue contando quem passou dele ou clicou para ver.
METRICA_COMPARAVEL = "engagedViews"

# O Analytics aceita até 200 vídeos por consulta.
VIDEOS_POR_CONSULTA = 200

# Depois da 1ª falha espera 1 dia, depois 2, 4 e 8; a 5ª encerra. Um vídeo que o
# YouTube não mede mais custa 5 consultas, e não uma por dia para sempre.
MAXIMO_DE_TENTATIVAS = 5


@dataclass(frozen=True)
class VideoPorMedir:
    video_id: str
    no_ar_em: datetime  # UTC, sem fuso (como no banco)


@dataclass(frozen=True)
class ConsultaDaMedida:
    """Os vídeos que foram ao ar no mesmo dia: a mesma janela, uma consulta só."""

    inicio: date
    fim: date
    video_ids: tuple[str, ...]


def quando_foi_ao_ar(publicado_em: datetime, agendado_para: datetime | None) -> datetime:
    """O instante em que o público pôde ver o vídeo (RN-65), em UTC sem fuso.

    O `publishedAt` da API pode ser a hora do ENVIO; no vídeo agendado, os 28 dias
    contam da data marcada.

        >>> quando_foi_ao_ar(datetime(2026, 9, 1), datetime(2026, 9, 11, tzinfo=UTC))
        datetime.datetime(2026, 9, 11, 0, 0)
    """
    if agendado_para is None:
        return publicado_em
    if agendado_para.tzinfo is not None:
        agendado_para = agendado_para.astimezone(UTC).replace(tzinfo=None)
    return max(publicado_em, agendado_para)


def dia_do_relatorio(instante: datetime) -> date:
    """O dia do instante (UTC, sem fuso) no fuso do Pacífico, o dos relatórios do YouTube.

    A regra do horário de verão está escrita aqui porque o Windows não traz a base de
    fusos que o `zoneinfo` lê.

        >>> dia_do_relatorio(datetime(2026, 7, 2, 6, 59))
        datetime.date(2026, 7, 1)
        >>> dia_do_relatorio(datetime(2026, 7, 2, 7, 0))
        datetime.date(2026, 7, 2)
    """
    # Do 2º domingo de março, 2h locais (10h UTC), ao 1º de novembro, 2h locais (9h UTC).
    comeco = _domingo_desde(date(instante.year, 3, 8), hora_utc=10)
    fim = _domingo_desde(date(instante.year, 11, 1), hora_utc=9)
    horas = 7 if comeco <= instante < fim else 8
    return (instante - timedelta(hours=horas)).date()


def _domingo_desde(dia: date, *, hora_utc: int) -> datetime:
    domingo = dia + timedelta(days=6 - dia.weekday())
    return datetime(domingo.year, domingo.month, domingo.day, hora_utc)


def consultas_da_medida(
    videos: Iterable[VideoPorMedir], ultimo_dia_completo: date
) -> list[ConsultaDaMedida]:
    """As consultas a fazer, das janelas mais novas para as mais antigas.

    Só entra a janela que o YouTube já processou inteira. Ele corta em silêncio o dia
    que falta, e a medida sairia menor sem ninguém notar.
    """
    por_dia: dict[date, list[str]] = defaultdict(list)
    for video in videos:
        por_dia[dia_do_relatorio(video.no_ar_em)].append(video.video_id)

    consultas = []
    for inicio in sorted(por_dia, reverse=True):
        fim = inicio + timedelta(days=DIAS_DA_MEDIDA - 1)
        if fim > ultimo_dia_completo:
            continue
        ids = por_dia[inicio]
        for i in range(0, len(ids), VIDEOS_POR_CONSULTA):
            lote = tuple(ids[i : i + VIDEOS_POR_CONSULTA])
            consultas.append(ConsultaDaMedida(inicio=inicio, fim=fim, video_ids=lote))
    return consultas


def proxima_tentativa(tentativas: int, agora: datetime) -> datetime | None:
    """Quando tentar de novo depois da n-ésima falha; `None` = não tenta mais."""
    if tentativas >= MAXIMO_DE_TENTATIVAS:
        return None
    return agora + timedelta(days=2 ** (tentativas - 1))
