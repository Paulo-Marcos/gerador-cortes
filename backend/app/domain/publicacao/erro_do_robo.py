"""O que derruba o robô de publicação, em categorias que se contam (RN-55, #580).

A mensagem do erro diz o que houve naquele envio; a categoria diz onde agir. "A página
mudou" se conserta no código, "login" é do operador, e "navegador" quase sempre passa
na segunda tentativa. O que não casa com nenhuma fica em "outro", com a mensagem à
vista: escondê-lo estragaria a contagem.

Vale para o TikTok e o Instagram, onde há robô. O YouTube publica pela API e fica fora.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum

from app.domain.compartilhado.plataforma import Plataforma

REDES_DO_ROBO = frozenset(
    {Plataforma.TIKTOK, Plataforma.TIKTOK_HORIZONTAL, Plataforma.INSTAGRAM_REELS}
)

SEMANAS_NA_TELA = 8

# A frase é do app, dita antes de o navegador abrir: neste passo, só ela não quer dizer
# que a página mudou.
SEM_O_MP4 = "o MP4 do pacote nao esta em disco"


class CategoriaDoErro(StrEnum):
    PAGINA_MUDOU = "pagina_mudou"
    NAVEGADOR = "navegador"
    LOGIN = "login"
    API = "api"
    OUTRO = "outro"
    # Só na leitura: o erro gravado antes de a categoria existir.
    SEM_CATEGORIA = "sem_categoria"


# Nestes passos o robô procura um pedaço da página, e o que falha é não achá-lo. Os
# passos vêm por nome porque cada rede tem a sua lista. Fora daqui ficam `abrir` (o site
# não carregou), `processamento` e `revisao` (a rede recusou ou demorou): não dizem que
# a página mudou, e vão para "outro".
_PASSOS_DA_PAGINA = frozenset(
    {
        "compositor",
        "arquivo",
        "recorte",
        "avancar",
        "legenda",
        "capa",
        "agendamento",
    }
)
_PASSOS_DO_LOGIN = frozenset({"sessao", "conta"})


def categoria_do_passo(passo: str, detalhe: str = "") -> CategoriaDoErro:
    """A categoria de um roteiro que parou no meio, pelo passo em que parou.

    >>> categoria_do_passo("legenda").value
    'pagina_mudou'
    >>> categoria_do_passo("revisao").value
    'outro'
    """
    if passo in _PASSOS_DO_LOGIN:
        return CategoriaDoErro.LOGIN
    if passo in _PASSOS_DA_PAGINA and detalhe != SEM_O_MP4:
        return CategoriaDoErro.PAGINA_MUDOU
    return CategoriaDoErro.OUTRO


@dataclass(frozen=True)
class ErroContado:
    """Um erro como a contagem o vê. `dia` já vem no fuso do operador."""

    dia: date
    categoria: CategoriaDoErro
    resolvido_sozinho: bool = False


@dataclass(frozen=True)
class SemanaDeErros:
    inicio: date
    fim: date
    por_categoria: dict[CategoriaDoErro, int]
    # O que a nova tentativa resolveu não chegou ao operador: conta à parte do total.
    resolvidos_sozinhos: int

    @property
    def total(self) -> int:
        return sum(self.por_categoria.values())


def inicio_da_semana(dia: date) -> date:
    """A segunda-feira da semana de `dia`."""
    return dia - timedelta(days=dia.weekday())


def primeira_semana_na_tela(hoje: date) -> date:
    return inicio_da_semana(hoje) - timedelta(weeks=SEMANAS_NA_TELA - 1)


def contar_por_semana(erros: Iterable[ErroContado], hoje: date) -> list[SemanaDeErros]:
    """As últimas semanas, da atual para trás, de segunda a domingo.

    A semana sem erro aparece com zero: sumir com ela faria a tabela parecer contínua
    quando houve uma folga. O que é mais antigo que a janela fica de fora.
    """
    falhas: dict[date, Counter[CategoriaDoErro]] = {}
    resolvidos: Counter[date] = Counter()
    for erro in erros:
        inicio = inicio_da_semana(erro.dia)
        if erro.resolvido_sozinho:
            resolvidos[inicio] += 1
        else:
            falhas.setdefault(inicio, Counter())[erro.categoria] += 1

    atual = inicio_da_semana(hoje)
    semanas = [atual - timedelta(weeks=n) for n in range(SEMANAS_NA_TELA)]
    return [
        SemanaDeErros(
            inicio=inicio,
            fim=inicio + timedelta(days=6),
            por_categoria={c: falhas.get(inicio, Counter())[c] for c in CategoriaDoErro},
            resolvidos_sozinhos=resolvidos[inicio],
        )
        for inicio in semanas
    ]
