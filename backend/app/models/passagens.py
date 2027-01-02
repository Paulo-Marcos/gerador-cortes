"""Os temas do canal e as passagens das lives guardadas para eles (RN-60)."""

from datetime import datetime

from app.models.base import Base
from sqlalchemy import DateTime, Float, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column


class Tema(Base):
    """Um assunto para o qual o operador junta passagens de várias lives.

    Não é o tema visual do canal (`domain/canal/theme_library`) nem o `tema_central`
    do corte, que é o texto da IA sobre aquele corte.
    """

    __tablename__ = "temas"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    nome: Mapped[str] = mapped_column(String(80))
    # O nome sem caixa nem acento: "platao" e "Platão" são o mesmo tema.
    chave: Mapped[str] = mapped_column(String(160), unique=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class PassagemGuardada(Base):
    """Um intervalo da live guardado para um tema.

    Copia o que precisa e não aponta para o corte nem para o projeto: o Reanalisar
    apaga os cortes, e a passagem tem de sobreviver a ele e à exclusão da live.
    """

    __tablename__ = "passagens_guardadas"
    __table_args__ = (
        # No banco, e não só no serviço: o clique duplo chega em dois pedidos ao mesmo tempo.
        UniqueConstraint("tema_id", "video_id", "inicio_seg", "fim_seg"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    tema_id: Mapped[str] = mapped_column(String(36), ForeignKey("temas.id"))
    # O id do vídeo no YouTube: continua o mesmo se a live for baixada de novo.
    video_id: Mapped[str] = mapped_column(String(20), index=True)
    url_da_live: Mapped[str] = mapped_column(String(500))
    data_da_live: Mapped[str] = mapped_column(String(20), default="")
    # Vazio nas guardadas antes de ele ser copiado, se a live já não estava no app.
    titulo_da_live: Mapped[str] = mapped_column(String(500), default="")
    # Em tempo de LIVE, como as bordas do corte.
    inicio_seg: Mapped[float] = mapped_column(Float)
    fim_seg: Mapped[float] = mapped_column(Float)
    # O que foi dito no intervalo, na ordem da live. Vazia = sem fala transcrita ali.
    fala: Mapped[str] = mapped_column(Text, default="")
    # O porquê, escrito pelo operador; opcional.
    anotacao: Mapped[str] = mapped_column(Text, default="")
    # O atraso da webcam no intervalo, JSON de `domain/projeto/trecho_da_live`. Nulo: a live
    # ainda está no app, ou nunca foi medida (RN-69).
    sincronia: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Montagem(Base):
    """O vídeo que o operador está montando com as passagens de um tema (RN-66).

    Mora à parte do tema porque guarda cópias: ver `domain/passagem/montagem`. A tela usa
    uma por tema, a mais recente; o banco não prende isso, porque tirar uma restrição do
    SQLite pede refazer a tabela.
    """

    __tablename__ = "montagens"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    tema_id: Mapped[str] = mapped_column(String(36), ForeignKey("temas.id"), index=True)
    # Lista JSON de `ItemDaMontagem`, na ordem do vídeo: a ordem É a lista.
    itens: Mapped[str] = mapped_column(Text)
    # RN-93: o id do vídeo da live de que esta montagem é o resumo; nulo na que o operador
    # começou.
    resumo_da_live: Mapped[str | None] = mapped_column(String(20), nullable=True, default=None)
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )
