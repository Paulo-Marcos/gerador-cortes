"""O resultado da conferência da legenda de cada short (RN-58)."""

from datetime import datetime

from app.models.base import Base
from sqlalchemy import DateTime, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column


class ConferenciaDaLegenda(Base):
    """A última conferência de um short: uma linha por short, trocada a cada medida.

    Tabela própria, e não colunas em `shorts`: gravar no short mexeria no
    `atualizado_em` dele, que ordena a tela dos prontos.
    """

    __tablename__ = "conferencias_da_legenda"

    # Sem FK: uma conferência que termina depois de o short ser apagado não é erro.
    short_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    # A assinatura do MP4 medido: outra no disco quer dizer resultado desatualizado.
    arquivo: Mapped[str] = mapped_column(String(60), default="")
    # sincronizada | fora | sem_medida
    situacao: Mapped[str] = mapped_column(String(20))
    motivo: Mapped[str] = mapped_column(String(40), default="")
    # Positivo: a legenda aparece antes da voz.
    desvio_ms: Mapped[int] = mapped_column(Integer, default=0)
    # constante | cresce | trecho
    padrao: Mapped[str] = mapped_column(String(20), default="")
    comeca_em_seg: Mapped[float] = mapped_column(Float, default=0.0)
    palavras_casadas: Mapped[int] = mapped_column(Integer, default=0)
    palavras_da_legenda: Mapped[int] = mapped_column(Integer, default=0)
    # De onde a legenda do render veio; vazio = render anterior à conferência.
    fonte_da_legenda: Mapped[str] = mapped_column(String(20), default="")
    conferido_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
