"""Modelos SQLAlchemy para o CortadorLive.

O pacote reexporta tudo para que `from app.models import X` siga valendo.
"""

from app.models.assuntos import AssuntoDaLive
from app.models.base import (
    Base,
    StatusCorte,
    StatusLiveCandidata,
    StatusProjeto,
    StatusShort,
)
from app.models.canal import (
    AvaliacaoBruto,
    AvaliacaoThumbnail,
    LayoutPreset,
    LiveCandidata,
    YoutubeVideoStat,
)
from app.models.capas import UltimoPedidoDeCapa
from app.models.conferencia_da_legenda import ConferenciaDaLegenda
from app.models.linha_do_tempo import MarcoDaEsteira
from app.models.medidas import CurvaDeRetencao, MedidaDos28Dias
from app.models.passagens import Montagem, PassagemGuardada, Tema
from app.models.projeto import Corte, MetadadoCorte, Projeto
from app.models.reels import LeituraDoReel, ReelDoInstagram
from app.models.shorts import (
    ErroDoRobo,
    MetadadoShort,
    PublicacaoSemCapa,
    PublicacaoShort,
    Short,
)
from app.models.snapshots import CorteSnapshot, ShortSnapshot

__all__ = [
    "AssuntoDaLive",
    "AvaliacaoBruto",
    "AvaliacaoThumbnail",
    "Base",
    "ConferenciaDaLegenda",
    "Corte",
    "CorteSnapshot",
    "ErroDoRobo",
    "LayoutPreset",
    "LiveCandidata",
    "MarcoDaEsteira",
    "MedidaDos28Dias",
    "LeituraDoReel",
    "ReelDoInstagram",
    "CurvaDeRetencao",
    "MetadadoCorte",
    "MetadadoShort",
    "Montagem",
    "PassagemGuardada",
    "Projeto",
    "PublicacaoSemCapa",
    "PublicacaoShort",
    "Short",
    "ShortSnapshot",
    "StatusCorte",
    "StatusLiveCandidata",
    "StatusProjeto",
    "StatusShort",
    "Tema",
    "UltimoPedidoDeCapa",
    "YoutubeVideoStat",
]
