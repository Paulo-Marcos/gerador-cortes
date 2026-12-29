"""Os Reels da conta do canal e o que foi lido deles (RN-87)."""

from datetime import datetime

from app.models.base import Base
from sqlalchemy import DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column


class ReelDoInstagram(Base):
    """Um Reel da conta, publicado pelo app, pelo robô ou à mão.

    Sem FK: a medida sobrevive ao short apagado. `short_id` vazio quer dizer que não
    há prova de qual short é; ligar por palpite trocaria o desempenho de um pelo de outro.
    """

    __tablename__ = "reels_do_instagram"

    midia_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    # A conta de onde ele foi lido: se o canal trocar de conta, os da antiga não contam.
    conta_id: Mapped[str] = mapped_column(String(50), index=True)
    short_id: Mapped[str] = mapped_column(String(36), default="")
    permalink: Mapped[str] = mapped_column(String(500), default="")
    # UTC, a hora em que foi ao ar segundo a Meta (a do app, até a primeira leitura).
    publicado_em: Mapped[datetime] = mapped_column(DateTime)


class LeituraDoReel(Base):
    """O acumulado do Reel num instante. A Meta não guarda o de ontem: quem guarda é o app."""

    __tablename__ = "leituras_dos_reels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    midia_id: Mapped[str] = mapped_column(String(50), index=True)
    lido_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    views: Mapped[int] = mapped_column(Integer)
    # Nulas quando a Meta não devolve a métrica: não é o mesmo que zero.
    alcance: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)
    curtidas: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)
    comentarios: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)
    compartilhamentos: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)
    salvos: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)
