"""Linha do tempo da esteira: quando cada peça entrou em cada estação (D-1329).

O status do projeto, do corte, do short e da publicação diz onde a peça está,
mas não desde quando: a análise da D-1310 teve de inferir a espera de cada
estação por log. Aqui cada mudança de status gravada vira um marco com hora.

O registro mora na sessão, e não em cada serviço: as mudanças vêm de dezenas de
lugares (ingestão, análise, aprovação, render, lote de publicação), e um ouvinte
do flush pega todas, inclusive as que vierem depois, sem ninguém lembrar de
chamá-lo. O corte publicado também não muda de status: o ouvinte vigia os campos
que dizem que ele subiu. O render e o envio ao YouTube não mudam nada ao começar;
eles gravam os próprios marcos (`services/linha_do_tempo.py`).
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime

from app.models.base import Base
from app.models.projeto import Corte, Projeto
from app.models.shorts import PublicacaoShort, Short
from sqlalchemy import DateTime, String, event, insert, inspect
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Mapped, Session, mapped_column

logger = logging.getLogger(__name__)


class MarcoDaEsteira(Base):
    """Uma peça chegou a um ponto da esteira. Só se acrescenta; nada edita."""

    __tablename__ = "linha_do_tempo"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    # projeto | corte | short | publicacao
    entidade: Mapped[str] = mapped_column(String(20))
    # Sem FK: o marco sobrevive à peça apagada, como o snapshot (D-993).
    entidade_id: Mapped[str] = mapped_column(String(36), index=True)
    # O status novo (`baixando`, `aprovado`...), `publicado_<rede>` ou um marco
    # de `services/linha_do_tempo.py`.
    marco: Mapped[str] = mapped_column(String(40))
    anterior: Mapped[str] = mapped_column(String(40), default="")
    em: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


# Classe vigiada -> (nome da entidade, coluna de status).
_VIGIADOS: dict[type, tuple[str, str]] = {
    Projeto: ("projeto", "status"),
    Corte: ("corte", "status"),
    Short: ("short", "status"),
    PublicacaoShort: ("publicacao", "estado"),
}

# O corte continua `processado` depois de publicado; estes campos é que contam.
_PUBLICACAO_DO_CORTE = {
    "youtube_video_id": "publicado_youtube",
    "tiktok_publicado_em": "publicado_tiktok",
}


def _texto(valor) -> str:
    # Em memória o status pode ser o enum; `str()` de um enum misto devolve o nome.
    return "" if valor is None else str(getattr(valor, "value", valor))


def _mudanca_de_status(obj, campo: str, nova: bool) -> tuple[str, str] | None:
    historico = inspect(obj).attrs[campo].history
    if nova:
        # Peça nova: o status pode ter vindo do default da coluna, que não
        # aparece no histórico; o valor já está no objeto depois do INSERT.
        return _texto(getattr(obj, campo)), ""
    if not historico.added:
        return None
    novo = _texto(historico.added[0])
    anterior = _texto(historico.deleted[0]) if historico.deleted else ""
    return (novo, anterior) if novo != anterior else None


def _publicacoes(obj) -> list[tuple[str, str]]:
    """Os marcos de um corte que acaba de ganhar a prova de que subiu."""
    if not isinstance(obj, Corte):
        return []
    atributos = inspect(obj).attrs
    return [
        (marco, "")
        for campo, marco in _PUBLICACAO_DO_CORTE.items()
        if any(atributos[campo].history.added or ())
    ]


@event.listens_for(Session, "after_flush")
def _anotar_marcos(session: Session, _contexto) -> None:
    """Grava, na mesma transação, um marco por mudança de status do flush.

    No `after_flush` os ids e defaults já existem e o histórico ainda está lá.
    O INSERT vai pela conexão, não por `session.add`, que o flush em curso
    não aceita.
    """
    agora = datetime.utcnow()
    linhas = []
    for nova, objetos in ((True, session.new), (False, session.dirty)):
        for obj in objetos:
            vigiado = _VIGIADOS.get(type(obj))
            if vigiado is None:
                continue
            entidade, campo = vigiado
            mudanca = _mudanca_de_status(obj, campo, nova)
            marcos = [mudanca] if mudanca is not None and mudanca[0] else []
            linhas.extend(
                {
                    "id": str(uuid.uuid4()),
                    "entidade": entidade,
                    "entidade_id": obj.id,
                    "marco": marco,
                    "anterior": anterior,
                    "em": agora,
                }
                for marco, anterior in marcos + _publicacoes(obj)
            )
    if not linhas:
        return
    try:
        session.connection().execute(insert(MarcoDaEsteira), linhas)
    except OperationalError as exc:
        # Só o banco sem a tabela (um canal que ainda não subiu depois da release)
        # se tolera. Disco cheio e erro de leitura podem fazer o SQLite desfazer a
        # transação inteira: engolidos, a mudança de status se perderia calada.
        if "no such table" not in str(exc):
            raise
        logger.warning("[linha do tempo] %d marco(s) não gravado(s): %s", len(linhas), exc)
