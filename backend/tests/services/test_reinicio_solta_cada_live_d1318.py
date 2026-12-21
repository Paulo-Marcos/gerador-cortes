"""D-1318: o "Reiniciar falhados" solta cada live assim que termina com ela.

A que falhou já pode ser tentada de novo pelo card, sem esperar as que ainda estão
na fila do mesmo pedido.
"""

import asyncio
import sys

import pytest
import pytest_asyncio
from app import database
from app.core.channel_paths import resolver_do_projeto
from app.domain.projeto.transcricao_utils import TranscricaoIndisponivelError
from app.models import Base, Projeto, StatusProjeto
from app.services import reinicio_da_live
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


@pytest_asyncio.fixture
async def fabrica(tmp_path, monkeypatch):
    engine = create_async_engine(f"sqlite+aiosqlite:///{(tmp_path / 'p.db').as_posix()}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    f = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    original = database.AsyncSessionLocal
    for modulo in list(sys.modules.values()):
        if getattr(modulo, "AsyncSessionLocal", None) is original:
            monkeypatch.setattr(modulo, "AsyncSessionLocal", f)
    yield f
    await engine.dispose()


async def _gravar_com_video(fabrica, projeto_id: str) -> None:
    arquivo = resolver_do_projeto("video.mkv", projeto_id)
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_bytes(b"mkv")
    async with fabrica() as db:
        db.add(
            Projeto(
                id=projeto_id,
                youtube_url="https://youtu.be/live",
                status=StatusProjeto.ERRO,
                arquivo_video_path="video.mkv",
            )
        )
        await db.commit()


@pytest.mark.asyncio
async def test_a_live_que_falhou_no_global_ja_pode_ser_tentada_de_novo(fabrica, monkeypatch):
    await _gravar_com_video(fabrica, "a")
    await _gravar_com_video(fabrica, "b")
    pedidos: list[str] = []
    parada, liberada = asyncio.Event(), asyncio.Event()

    # A primeira legenda falha; a segunda deixa o global parado no download.
    async def _refazer(projeto, db):
        pedidos.append(projeto.id)
        if len(pedidos) == 1:
            raise TranscricaoIndisponivelError("O YouTube ainda não publicou a legenda.")
        if len(pedidos) == 2:
            parada.set()
            await liberada.wait()
        return {"message": "Comecei a transcrever o áudio no computador."}

    monkeypatch.setattr(reinicio_da_live, "refazer_transcricao_da_live", _refazer)
    do_global = asyncio.create_task(reinicio_da_live.reiniciar_falhadas())
    await asyncio.wait_for(parada.wait(), 5)

    de_novo = await reinicio_da_live.reiniciar_live(pedidos[0])

    assert de_novo.projeto_id == pedidos[0]
    liberada.set()
    await do_global
