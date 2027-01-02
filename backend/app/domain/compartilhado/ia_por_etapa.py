"""RN-89: qual IA atende cada etapa quando o operador não escolheu outra no clique.

Irmã de `modelos_ia`, que diz o MODELO de cada faixa; aqui se diz a IA de cada etapa.
O gravado é PARCIAL (RN-10): etapa ausente herda o padrão de fábrica, que repete o que o
app fazia antes desta configuração existir.

Duas etapas aceitam mais do que "Claude ou Gemini": a análise da live roda com as duas
(RN-61), e os trechos podem seguir a IA que propôs o corte.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from app.domain.compartilhado.provider_ia import ProviderIA


class Etapa(StrEnum):
    ANALISE = "analise"
    TRECHOS = "trechos"
    ASSUNTOS = "assuntos"
    RESUMO_DA_LIVE = "resumo_da_live"
    AVALIACAO_DO_BRUTO = "avaliacao_do_bruto"
    CENAS = "cenas"
    METADADOS = "metadados"
    THUMBNAIL = "thumbnail"
    CAPA_TIKTOK = "capa_tiktok"
    SHORTS = "shorts"
    GANCHO = "gancho"
    POST_DO_SHORT = "post_do_short"
    CAPA_DO_SHORT = "capa_do_short"
    PADROES_DE_THUMBNAIL = "padroes_de_thumbnail"
    SENTIMENTO = "sentimento"
    NOVIDADES = "novidades"


CLAUDE: ProviderIA = "claude"
GEMINI: ProviderIA = "gemini"
AS_DUAS = "as_duas"
QUEM_PROPOS = "quem_propos"

# RN-90: mora no mesmo JSON das etapas. Só o desligado se grava: ausente, a troca vale.
TROCA = "trocar_sozinha"
DESLIGADA = "nao"

# A ordem da análise com as duas; a segunda também é a reserva do mapa de assuntos (RN-75).
IAS: tuple[ProviderIA, ...] = (CLAUDE, GEMINI)

PADRAO: dict[Etapa, str] = {
    **dict.fromkeys(Etapa, CLAUDE),
    Etapa.ANALISE: AS_DUAS,
    Etapa.TRECHOS: QUEM_PROPOS,
}


def opcoes_de(etapa: Etapa) -> tuple[str, ...]:
    """O que a etapa aceita, com o padrão de fábrica primeiro."""
    return tuple(dict.fromkeys((PADRAO[etapa], *IAS)))


@dataclass(frozen=True)
class IasPorEtapa:
    """As escolhas vigentes do canal, já completas com o padrão de fábrica."""

    escolhas: Mapping[Etapa, str]
    # RN-90: com a IA da etapa fora, a outra faz o que ninguém pediu pelo nome.
    troca_sozinha: bool = True

    def da(self, etapa: Etapa) -> ProviderIA:
        """A IA de uma chamada só. Onde a escolha é "as duas" ou "quem propôs", o Claude,
        que é a primeira da fila e quem atendia o clique sem escolha."""
        return GEMINI if self.escolhas[etapa] == GEMINI else CLAUDE

    @property
    def da_analise(self) -> tuple[ProviderIA, ...]:
        """Quem analisa a live na cadeia (RN-61), na ordem."""
        return IAS if self.escolhas[Etapa.ANALISE] == AS_DUAS else (self.da(Etapa.ANALISE),)

    @property
    def fixa_dos_trechos(self) -> ProviderIA | None:
        """None: os trechos de um corte são da IA que o propôs."""
        return None if self.escolhas[Etapa.TRECHOS] == QUEM_PROPOS else self.da(Etapa.TRECHOS)

    @property
    def dos_assuntos(self) -> tuple[ProviderIA, ...]:
        """Quem tenta o mapa primeiro e quem o faz se a primeira falhar (RN-75)."""
        primeira = self.da(Etapa.ASSUNTOS)
        return (primeira, *(ia for ia in IAS if ia != primeira))


def completar(gravado: Mapping[str, object]) -> IasPorEtapa:
    """O gravado do canal com o padrão no que falta. Etapa que não existe mais e valor que
    ela não aceita não contam."""
    escolhas = dict(PADRAO)
    for etapa in Etapa:
        valor = gravado.get(etapa.value)
        if isinstance(valor, str) and valor in opcoes_de(etapa):
            escolhas[etapa] = valor
    return IasPorEtapa(escolhas, troca_sozinha=gravado.get(TROCA) != DESLIGADA)


def so_o_que_difere(gravado: Mapping[str, object]) -> dict[str, str]:
    """O que gravar: só o que foge do padrão."""
    completas = completar(gravado)
    etapas = {e.value: v for e, v in completas.escolhas.items() if v != PADRAO[e]}
    return etapas if completas.troca_sozinha else {**etapas, TROCA: DESLIGADA}
