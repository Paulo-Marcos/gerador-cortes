import logging
from typing import Annotated

import aiosqlite
from app.core.channel_paths import database_url
from app.domain.compartilhado.erros import GravacaoFalhou
from app.migrations import migrar_schema
from fastapi import Depends
from sqlalchemy import event
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

logger = logging.getLogger(__name__)

# Quanto uma escrita espera outra terminar antes de "database is locked".
_ESPERA_PELO_BANCO_MS = 30_000

# Derivado da raiz do canal ativo (channel_paths) — costura unica do epico
# Multi-canal. Hoje resolve para a mesma string de sempre (PROJETOS_DIR/projetos.db).
DATABASE_URL = database_url()


def abrir_conexao(*args, **opcoes) -> aiosqlite.Connection:
    """Conexão que aceita ser parada mais de uma vez.

    Cancelada duas vezes enquanto fecha, ela recebe um pedido de parada do SQLAlchemy e
    outro do próprio aiosqlite. A thread sai no primeiro e nunca responde ao segundo: quem
    o esperava prendia o encerramento.
    """
    conexao = aiosqlite.connect(*args, **opcoes)
    parar = conexao.stop
    pedida = False

    def parar_uma_vez():
        nonlocal pedida
        if pedida:
            return None
        pedida = True
        return parar()

    conexao.stop = parar_uma_vez
    # O SQLAlchemy só faz isto na conexão que ele mesmo abre.
    conexao._thread.daemon = True
    return conexao


engine = create_async_engine(
    DATABASE_URL,
    echo=False,
    connect_args={
        "async_creator_fn": abrir_conexao,
        "check_same_thread": False,
        "timeout": 30,  # aguarda até 30s antes de lançar "database is locked"
    },
)


# Configura PRAGMAs em toda nova conexão bruta (sync listener é compatível com aiosqlite)
@event.listens_for(engine.sync_engine, "connect")
def _set_sqlite_pragmas(dbapi_conn, connection_record):
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")  # WAL: leituras concorrentes durante escritas
    cursor.execute(
        f"PRAGMA busy_timeout={_ESPERA_PELO_BANCO_MS}"
    )  # 30s de espera antes de "database is locked"
    cursor.execute("PRAGMA synchronous=NORMAL")  # mais rápido, ainda seguro com WAL
    cursor.close()


AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def init_db():
    """Deixa o schema do banco em dia no boot, por um caminho só (D-701)."""
    async with engine.begin() as conn:
        await migrar_schema(conn)


async def _gravar(session: AsyncSession) -> None:
    try:
        await session.commit()
    except SQLAlchemyError as erro:
        logger.exception("O banco recusou gravar o pedido")
        raise GravacaoFalhou("Não foi possível salvar. Nada mudou; tente de novo.") from erro


async def sessao_do_pedido():
    """Abre a sessão, grava no fim da rota e desfaz tudo se algo falhar."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await _gravar(session)
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def get_db(
    db: Annotated[AsyncSession, Depends(sessao_do_pedido, scope="function")],
) -> AsyncSession:
    """A sessão do banco de uma rota, gravada ANTES de a resposta sair.

    Sem o `scope`, o FastAPI só termina a dependência depois de responder: a tela
    recebia sucesso de uma gravação que ainda podia falhar, e o pedido seguinte podia
    não ver o que acabou de ser salvo. Fica aqui para nenhuma rota precisar lembrar.
    """
    return db
