"""O que os estudos externos dizem de cada rede: o último recurso da sugestão (RN-86).

São médias do mundo inteiro e divergem entre si, então apontam uma direção e nada mais.
Fontes, datas e limites em `docs/dominio/horarios-de-publicacao.md`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from app.domain.publicacao.escalonamento import TODOS_OS_DIAS, FaixaDoPublico, Intensidade

# Fora do que o estudo aponta: horas de gente acordada valem alguma coisa; a madrugada, não.
PRIMEIRA_HORA_ACORDADA = 7
ULTIMA_HORA_ACORDADA = 23


@dataclass(frozen=True)
class Estudo:
    """`frequencia` vazia = não achamos número com fonte para esta rede."""

    fonte: str
    url: str
    lido_em: date
    resumo: str
    frequencia: str
    faixas: tuple[FaixaDoPublico, ...]


def _horas_fortes(por_dia: dict[int, tuple[int, ...]]) -> tuple[FaixaDoPublico, ...]:
    return tuple(
        FaixaDoPublico(
            dia, hora, hora + 1, Intensidade.FORTE if hora in fortes else Intensidade.MEDIO
        )
        for dia, fortes in sorted(por_dia.items())
        for hora in range(PRIMEIRA_HORA_ACORDADA, ULTIMA_HORA_ACORDADA)
    )


def _todo_dia(inicio: int, fim: int) -> tuple[FaixaDoPublico, ...]:
    return _horas_fortes(dict.fromkeys(TODOS_OS_DIAS, tuple(range(inicio, fim))))


_LIDO_EM = date(2026, 12, 27)

_TIKTOK = Estudo(
    fonte="Buffer, 7,1 milhões de posts",
    url="https://buffer.com/resources/best-time-to-post-on-tiktok/",
    lido_em=_LIDO_EM,
    resumo=(
        "Das 18h às 23h na maioria dos dias. Evidência fraca: o primeiro lugar muda muito de "
        "um dia para o outro."
    ),
    frequencia=(
        "O ganho por post cresce até 11 ou mais por semana, mas o post típico rende o mesmo "
        "(Buffer, 11,4 milhões de posts)."
    ),
    faixas=_todo_dia(18, 23),
)

_YOUTUBE = "https://buffer.com/resources/best-time-to-post-on-youtube/"
_FREQUENCIA_NO_YOUTUBE = (
    "O YouTube não vê relação entre crescer e o tempo entre envios. Cada inscrito recebe no "
    "máximo 3 avisos do canal em 24 horas."
)

ESTUDOS: dict[str, Estudo] = {
    "youtube": Estudo(
        fonte="Buffer, 1,8 milhão de vídeos",
        url=_YOUTUBE,
        lido_em=_LIDO_EM,
        resumo=(
            "Vídeo longo vai melhor de manhã e no começo da tarde, com o domingo às 10h na "
            "frente. Evidência média: o YouTube diz que a hora não tem efeito conhecido no longo prazo."
        ),
        frequencia=_FREQUENCIA_NO_YOUTUBE,
        # As três melhores horas de cada dia, de segunda a domingo.
        faixas=_horas_fortes(
            {
                0: (7, 9, 22),
                1: (8, 9, 11),
                2: (7, 15, 17),
                3: (7, 17, 18),
                4: (11, 12, 15),
                5: (10, 12, 15),
                6: (9, 10, 12),
            }
        ),
    ),
    "youtube_shorts": Estudo(
        fonte="Buffer, 1,8 milhão de vídeos",
        url=_YOUTUBE,
        lido_em=_LIDO_EM,
        resumo=(
            "Shorts vão melhor às 16h, 18h e 19h, com a sexta na frente. Evidência média: o "
            "estudo mede engajamento, e não views."
        ),
        frequencia=_FREQUENCIA_NO_YOUTUBE,
        faixas=_todo_dia(16, 20),
    ),
    "tiktok": _TIKTOK,
    "tiktok_horizontal": _TIKTOK,
    "instagram_reels": Estudo(
        fonte="Buffer, 9,6 milhões de posts",
        url="https://buffer.com/resources/when-is-the-best-time-to-post-on-instagram/",
        lido_em=_LIDO_EM,
        resumo=(
            "Reels vão melhor das 18h às 23h, com quarta e quinta na frente. Evidência média: "
            "estudos anteriores da mesma fonte apontam 15h e 18h."
        ),
        frequencia=(
            "Quem mais cresce publica 10 ou mais Reels por mês, diz o Instagram; outro estudo "
            "não viu diferença por ritmo (Virlo, 498 contas)."
        ),
        faixas=_todo_dia(18, 23),
    ),
}
