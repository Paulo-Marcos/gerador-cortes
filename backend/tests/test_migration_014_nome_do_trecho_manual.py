"""RN-91: o short antigo que já tinha post deixa de se chamar "Trecho manual"."""

import pytest
from app.migrations import aplicar_migrations
from app.models import Base
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine


@pytest.mark.asyncio
async def test_o_titulo_do_post_vira_o_nome_e_o_resto_fica(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'canal.db'}")
    shorts = {
        "com-post": ("Trecho manual #1", "A conta não fecha"),
        "sem-post": ("Trecho manual #2", ""),
        "rotulo-no-post": ("Trecho manual #3", "Trecho manual #3"),
        "digitado": ("O erro dos juros", "Outro título"),
    }
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            await conn.execute(text("PRAGMA foreign_keys = OFF"))
            for numero, (id_, (nome, post)) in enumerate(shorts.items(), start=1):
                await _inserir(conn, "shorts", id=id_, corte_id="c1", numero=numero, nome=nome)
                await _inserir(conn, "metadados_shorts", id=f"m-{id_}", short_id=id_, post=post)
            await conn.execute(text("PRAGMA user_version = 13"))
            await aplicar_migrations(conn)
            nomes = dict(
                (await conn.execute(text("SELECT id, titulo_sugerido FROM shorts"))).fetchall()
            )
    finally:
        await engine.dispose()

    assert nomes == {
        "com-post": "A conta não fecha",
        "sem-post": "Trecho manual #2",
        "rotulo-no-post": "Trecho manual #3",
        "digitado": "O erro dos juros",
    }


async def _inserir(conn, tabela: str, **valores):
    """Pelo modelo, que preenche as colunas obrigatórias com o default delas."""
    renome = {"nome": "titulo_sugerido", "post": "titulo_youtube"}
    await conn.execute(
        Base.metadata.tables[tabela]
        .insert()
        .values(**{renome.get(chave, chave): valor for chave, valor in valores.items()})
    )
