"""Os erros do robô de publicação: gravar cada um e contá-los por semana (RN-55, #580).

Cada erro vira uma linha própria em `erros_do_robo`, e não uma coluna no registro do
envio: o "publiquei" reescreve aquele registro, o envio avulso nem tem um, e a falha que
a nova tentativa resolveu precisa contar sem deixar o envio com cara de erro.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from app.database import AsyncSessionLocal
from app.domain.publicacao.erro_do_robo import (
    REDES_DO_ROBO,
    CategoriaDoErro,
    ErroContado,
    SemanaDeErros,
    contar_por_semana,
    primeira_semana_na_tela,
)
from app.domain.publicacao.publicacao import LIMITES, ModoPublicacao, Plataforma
from app.domain.publicacao.ritmo_publicacao import EstadoItem
from app.models import ErroDoRobo, PublicacaoShort
from app.services import registro_do_lote
from app.services.causa_do_erro_do_robo import classificar, limpar_mensagem, mensagem_do_erro
from app.services.itens_do_lote import ItemDoLote
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

RECENTES_NA_TELA = 50
_MENSAGEM_CHARS = 1000


@dataclass(frozen=True)
class Envio:
    """De quem é o erro. `registro_id` é a linha do lote; vazio no envio avulso."""

    alvo_tipo: str
    alvo_id: str
    plataforma: str
    modo: str
    registro_id: str = ""


def envio_do_item(item: ItemDoLote) -> Envio:
    return Envio(item.alvo_tipo, item.alvo_id, item.plataforma.value, item.modo, item.registro_id)


def _agora() -> datetime:
    """UTC sem fuso, como o banco guarda; os testes trocam este relógio."""
    return datetime.utcnow()


def _no_fuso_local(utc_sem_fuso: datetime) -> datetime:
    """A semana é a do operador: domingo à noite em Brasília já é segunda em UTC."""
    return utc_sem_fuso.replace(tzinfo=UTC).astimezone()


def anotar(db: AsyncSession, envio: Envio, erro: Exception, *, resolvido: bool = False) -> None:
    """Põe o erro na sessão de quem chama.

    Fica fora da conta o que não é do robô: o YouTube, e o modo manual, em que o app só
    monta a pasta do pacote e quem sobe é o operador.
    """
    if envio.plataforma not in REDES_DO_ROBO or envio.modo == ModoPublicacao.MANUAL:
        return
    db.add(
        ErroDoRobo(
            id=str(uuid.uuid4()),
            publicacao_id=envio.registro_id,
            alvo_tipo=envio.alvo_tipo,
            alvo_id=envio.alvo_id,
            plataforma=envio.plataforma,
            categoria=classificar(erro).value,
            mensagem=mensagem_do_erro(erro)[:_MENSAGEM_CHARS],
            resolvido_sozinho=resolvido,
            ocorrido_em=_agora(),
        )
    )


async def registrar(envio: Envio, erro: Exception, *, resolvido: bool = False) -> None:
    """Grava o erro em transação própria. Contar nunca derruba o envio."""
    try:
        async with AsyncSessionLocal() as db, db.begin():
            anotar(db, envio, erro, resolvido=resolvido)
    except Exception as exc:  # noqa: BLE001 — a estatística vale menos que o envio
        logger.warning("[Robô] não gravei o erro de %s: %s", envio.alvo_id[:8], exc)


@dataclass(frozen=True)
class _Linha:
    """Um erro lido, venha da tabela nova ou de um envio antigo."""

    alvo_tipo: str
    alvo_id: str
    plataforma: str
    categoria: CategoriaDoErro
    mensagem: str
    resolvido_sozinho: bool
    ocorrido_em: datetime


async def listar() -> dict:
    """A contagem das últimas semanas e os erros mais recentes, com a mensagem original."""
    hoje = _no_fuso_local(_agora()).date()
    desde = _inicio_em_utc(primeira_semana_na_tela(hoje))
    async with AsyncSessionLocal() as db:
        linhas = [*await _gravados(db, desde), *await _sem_categoria(db, desde)]
    linhas.sort(key=lambda linha: linha.ocorrido_em, reverse=True)

    semanas = contar_por_semana(
        (
            ErroContado(
                _no_fuso_local(linha.ocorrido_em).date(), linha.categoria, linha.resolvido_sozinho
            )
            for linha in linhas
        ),
        hoje,
    )
    recentes = linhas[:RECENTES_NA_TELA]
    rotulos = await registro_do_lote.rotulos_dos_alvos(
        [(linha.alvo_tipo, linha.alvo_id) for linha in recentes]
    )
    return {
        "semanas": [_descrever_semana(semana) for semana in semanas],
        "recentes": [_descrever(linha, rotulos.get(linha.alvo_id, "")) for linha in recentes],
    }


def _inicio_em_utc(dia: date) -> datetime:
    """Um dia de folga cobre qualquer fuso; quem corta na semana certa é a contagem."""
    return datetime.combine(dia, time.min) - timedelta(days=1)


async def _gravados(db: AsyncSession, desde: datetime) -> list[_Linha]:
    erros = await db.scalars(select(ErroDoRobo).where(ErroDoRobo.ocorrido_em >= desde))
    return [
        _Linha(
            alvo_tipo=erro.alvo_tipo,
            alvo_id=erro.alvo_id,
            plataforma=erro.plataforma,
            categoria=CategoriaDoErro(erro.categoria),
            mensagem=erro.mensagem,
            resolvido_sozinho=erro.resolvido_sozinho,
            ocorrido_em=erro.ocorrido_em,
        )
        for erro in erros
    ]


async def _sem_categoria(db: AsyncSession, desde: datetime) -> list[_Linha]:
    """Os envios que falharam antes de a categoria existir.

    Ficam como "sem categoria", e não reclassificados pelo texto: a exceção que dizia a
    causa se perdeu, e adivinhar misturaria palpite com medida. O modo vazio é o que os
    reconhece: todo envio de agora guarda o seu.
    """
    antigos = await db.scalars(
        select(PublicacaoShort).where(
            PublicacaoShort.estado == EstadoItem.ERRO.value,
            PublicacaoShort.plataforma.in_([rede.value for rede in REDES_DO_ROBO]),
            PublicacaoShort.atualizado_em >= desde,
            PublicacaoShort.modo == "",
        )
    )
    return [
        _Linha(
            alvo_tipo=envio.alvo_tipo,
            alvo_id=envio.alvo_id,
            plataforma=envio.plataforma,
            categoria=CategoriaDoErro.SEM_CATEGORIA,
            mensagem=limpar_mensagem(envio.detalhe)[:_MENSAGEM_CHARS],
            resolvido_sozinho=False,
            ocorrido_em=envio.atualizado_em,
        )
        for envio in antigos
    ]


def _descrever_semana(semana: SemanaDeErros) -> dict:
    return {
        "inicio": semana.inicio.isoformat(),
        "fim": semana.fim.isoformat(),
        "por_categoria": {c.value: n for c, n in semana.por_categoria.items()},
        "total": semana.total,
        "resolvidos_sozinhos": semana.resolvidos_sozinhos,
    }


def _descrever(linha: _Linha, rotulo: str) -> dict:
    return {
        # O dia e a hora do operador, prontos para a tela.
        "ocorrido_em": _no_fuso_local(linha.ocorrido_em).strftime("%Y-%m-%dT%H:%M"),
        "alvo_id": linha.alvo_id,
        "plataforma_rotulo": LIMITES[Plataforma(linha.plataforma)].rotulo,
        "rotulo": rotulo,
        "categoria": linha.categoria.value,
        "mensagem": linha.mensagem,
        "resolvido_sozinho": linha.resolvido_sozinho,
    }
