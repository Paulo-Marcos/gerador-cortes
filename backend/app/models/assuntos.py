"""O mapa de assuntos da live (RN-75)."""

from datetime import datetime

from app.models.base import Base
from sqlalchemy import DateTime, Float, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column


class AssuntoDaLive(Base):
    """Um pedaço da live em que se fala de uma coisa só.

    Não é o `Tema`, que é do canal e junta passagens de várias lives: `tema_sugerido` é
    só um nome, e não cria tema nenhum.
    """

    __tablename__ = "assuntos_da_live"
    __table_args__ = (UniqueConstraint("projeto_id", "inicio_seg"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    projeto_id: Mapped[str] = mapped_column(String(36), ForeignKey("projetos.id"), index=True)
    # Em tempo de LIVE, como as bordas do corte.
    inicio_seg: Mapped[float] = mapped_column(Float)
    fim_seg: Mapped[float] = mapped_column(Float)
    titulo: Mapped[str] = mapped_column(String(80))
    resumo: Mapped[str] = mapped_column(Text, default="")
    tema_sugerido: Mapped[str] = mapped_column(String(80), default="")
    # "claude" ou "gemini"; "sem_fala" no intervalo em que ninguém fala, posto pelo código.
    origem: Mapped[str] = mapped_column(String(20))
    # Nulo: o operador ainda não disse se está certo.
    confirmado_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, default=None)
    # JSON do assunto como nasceu. Não muda: é com ele que se mede quanto a IA acertou.
    proposta: Mapped[str] = mapped_column(Text)
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
