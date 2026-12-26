"""Fotos congeladas do que a IA propôs: o corte (D-303) e o short (D-995)."""

from datetime import datetime

from app.models.base import Base
from sqlalchemy import DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column


class CorteSnapshot(Base):
    """D-303: snapshot imutável da proposta da IA no momento da importação.

    Congela a proposta ANTES da edição humana: é a régua proposta×final da telemetria.
    Só muda se a outra IA entrar no corte antes de o operador mexer nele (RN-53): a
    proposta passa a ser a dos dois modelos juntos, e a edição se mede contra ela.
    Corte sem snapshot foi criado na mão ou é anterior a ela.
    D-993: sobrevive ao corte. Riscar o corte grava `apagado_em` e o motivo
    (`domain/corte/motivo_apagado.py`; D-1088); `corte_id` não é FK (migration
    009), porque a linha guarda o id de um corte que pode não existir mais.
    """

    __tablename__ = "corte_snapshots"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    corte_id: Mapped[str] = mapped_column(String(36), unique=True, index=True)
    projeto_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    apagado_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, default=None)
    # D-1005: um ou mais slugs separados por "|" (cabem os seis do vocabulário).
    motivo_apagado: Mapped[str] = mapped_column(String(100), default="")
    numero: Mapped[int] = mapped_column(Integer, default=0)
    titulo_proposto: Mapped[str] = mapped_column(String(500), default="")
    tema_central: Mapped[str] = mapped_column(String(500), default="")
    resumo: Mapped[str] = mapped_column(Text, default="")
    justificativa: Mapped[str] = mapped_column(Text, default="")
    inicio_hms: Mapped[str] = mapped_column(String(20), default="00:00:00")
    fim_hms: Mapped[str] = mapped_column(String(20), default="00:00:00")
    inicio_seg: Mapped[float] = mapped_column(Float, default=0.0)
    fim_seg: Mapped[float] = mapped_column(Float, default=0.0)
    desvios: Mapped[str] = mapped_column(Text, default="[]")
    # D-302: espelho dos campos v2 da proposta (frase-gancho, contextualização,
    # score) — a telemetria mede a proposta v2 contra o corte final.
    frase_gancho_hms: Mapped[str] = mapped_column(String(20), default="")
    frase_gancho_texto: Mapped[str] = mapped_column(Text, default="")
    contextualizacao: Mapped[str] = mapped_column(Text, default="")
    score_json: Mapped[str] = mapped_column(Text, default="{}")
    # Quem propôs o corte: o provider da análise ("claude", "gemini"), "manual"
    # ou, no corte juntado (RN-53), os dois: "claude+gemini".
    origem_analise: Mapped[str] = mapped_column(String(30), default="claude")
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ShortSnapshot(Base):
    """O que a IA propôs para UM short, antes da mão do operador, e que não muda.

    É o `CorteSnapshot` (D-303) do short. Na D-989, as bordas e o score do
    shorts-expert só saíram do `llm_calls`, casando título — foi assim que se viu
    o operador esticar 43 de 65 shorts aceitos. Agora a régua proposta×final é
    esta linha (`domain/short/telemetria_shorts.py`).

    Sobrevive ao short, na forma que a D-993 deu ao snapshot do corte: `short_id`
    e `corte_id` não são FK. `apagado_em` era gravado pelo apagar do corte, que
    saiu na D-1106 (o riscado guarda os shorts); a telemetria conta como apagado
    o short que deixou de existir. `corte_id` é o corte em que o short NASCEU:
    juntar cortes move o short, não a origem da proposta.
    """

    __tablename__ = "short_snapshots"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    short_id: Mapped[str] = mapped_column(String(36), unique=True, index=True)
    corte_id: Mapped[str] = mapped_column(String(36), index=True)
    projeto_id: Mapped[str] = mapped_column(String(36), index=True)
    apagado_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, default=None)
    numero: Mapped[int] = mapped_column(Integer, default=0)
    titulo_sugerido: Mapped[str] = mapped_column(String(500), default="")
    gancho: Mapped[str] = mapped_column(Text, default="")
    inicio_seg: Mapped[float] = mapped_column(Float, default=0.0)
    fim_seg: Mapped[float] = mapped_column(Float, default=0.0)
    # RN-73: a proposta no tempo da live. Sem ela, um trecho que o corte removeu pareceria
    # borda movida pelo operador. A janela acima não é reescrita.
    na_live: Mapped[str] = mapped_column(Text, default="")
    score: Mapped[float] = mapped_column(Float, default=0.0)
    # Quem propôs: o provider ("claude", "gemini") e o modelo que ATENDEU a chamada.
    provedor: Mapped[str] = mapped_column(String(30), default="")
    modelo: Mapped[str] = mapped_column(String(100), default="")
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
