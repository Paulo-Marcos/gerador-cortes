"""A medida de cada vídeo do canal nos primeiros 28 dias (RN-65)."""

from datetime import date, datetime

from app.models.base import Base
from sqlalchemy import Date, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

MEDIDO = "medido"
FALHOU = "falhou"


class MedidaDos28Dias(Base):
    """Uma linha por vídeo; medida, não muda mais.

    Fica fora do `youtube_video_stats`, que a sincronização diária sobrescreve, e sem
    FK: sobrevive ao corte apagado. Vídeo sem linha aqui ainda não foi medido. Na linha
    que falhou os números são nulos, para não se confundirem com zero.
    """

    __tablename__ = "medidas_28_dias"

    video_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    estado: Mapped[str] = mapped_column(String(10))
    # Os dias medidos, no fuso do relatório (Pacífico); os dois entram na conta.
    inicio: Mapped[date] = mapped_column(Date)
    fim: Mapped[date] = mapped_column(Date)
    # Separa short de corte longo sem depender do vínculo com o app.
    duracao_seg: Mapped[float] = mapped_column(Float, default=0.0)
    # A contagem que o YouTube usa hoje; mudou em agosto de 2026.
    views: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)
    # A que serve para comparar antes e depois da mudança, com o nome dela junto.
    views_comparaveis: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)
    metrica_comparavel: Mapped[str] = mapped_column(String(40), default="")
    curtidas: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)
    comentarios: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)
    # Nula também no vídeo medido que ninguém viu: não há retenção sem público.
    retencao_media_pct: Mapped[float | None] = mapped_column(Float, nullable=True, default=None)
    medido_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, default=None)
    tentativas: Mapped[int] = mapped_column(Integer, default=0)
    # Nula na linha que falhou = desistiu.
    proxima_tentativa_em: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True, default=None
    )
    motivo_da_falha: Mapped[str] = mapped_column(Text, default="")


class CurvaDeRetencao(Base):
    """A curva do vídeo na mesma janela da medida (RN-70); guardada, não muda mais.

    Só para quem tem público bastante. Vídeo medido sem linha aqui espera a vez.
    """

    __tablename__ = "curvas_de_retencao"

    video_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    estado: Mapped[str] = mapped_column(String(10))
    # Lista JSON de 100 frações, uma por 1% do vídeo; vazia na linha que falhou.
    pontos_json: Mapped[str] = mapped_column(Text, default="[]")
    buscada_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, default=None)
    tentativas: Mapped[int] = mapped_column(Integer, default=0)
    # Nula na linha que falhou = desistiu.
    proxima_tentativa_em: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True, default=None
    )
    motivo_da_falha: Mapped[str] = mapped_column(Text, default="")
