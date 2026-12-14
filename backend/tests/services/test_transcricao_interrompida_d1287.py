"""D-1287: o reinício do backend não deixa a live presa em `transcrevendo`.

Só a tarefa de fundo da ingestão tira o projeto de `transcrevendo`. Com a
transcrição no computador (D-1286, cerca de 40 min numa live de 76 min), um
reinício no meio deixava o projeto nesse status para sempre: nem o
"Refazer transcrição" nem o "Reiniciar falhados" aceitam `transcrevendo`.
"""

import sys
from pathlib import Path

import pytest
import pytest_asyncio
from app import database
from app.models import Base, Projeto, StatusProjeto
from app.services import transcricao_interrompida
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
    async with f() as db:
        db.add_all(
            [
                # O reinício pegou a transcrição no computador: o vídeo já foi gravado.
                Projeto(
                    id="com-video",
                    youtube_url="https://youtu.be/a",
                    arquivo_video_path="video.mkv",
                    status=StatusProjeto.TRANSCREVENDO,
                ),
                # O reinício pegou o instante entre baixar o vídeo e registrá-lo.
                Projeto(
                    id="sem-video",
                    youtube_url="https://youtu.be/b",
                    status=StatusProjeto.TRANSCREVENDO,
                ),
                Projeto(
                    id="pronto",
                    youtube_url="https://youtu.be/c",
                    arquivo_video_path="video.mkv",
                    status=StatusProjeto.PRONTO,
                ),
            ]
        )
        await db.commit()
    yield f
    await engine.dispose()


async def _projeto(fabrica, projeto_id: str) -> Projeto:
    async with fabrica() as db:
        return await db.get(Projeto, projeto_id)


@pytest.mark.asyncio
async def test_a_live_com_video_vai_para_erro_e_aponta_o_refazer(fabrica):
    total = await transcricao_interrompida.destravar_transcricoes_interrompidas()

    projeto = await _projeto(fabrica, "com-video")
    assert total == 2
    assert projeto.status == StatusProjeto.ERRO
    assert "reinício" in projeto.erro_msg
    assert "Refazer transcrição" in projeto.erro_msg


@pytest.mark.asyncio
async def test_a_live_sem_video_aponta_o_reiniciar_falhados(fabrica):
    await transcricao_interrompida.destravar_transcricoes_interrompidas()

    projeto = await _projeto(fabrica, "sem-video")
    assert projeto.status == StatusProjeto.ERRO
    assert "Reiniciar falhados" in projeto.erro_msg


@pytest.mark.asyncio
async def test_o_que_nao_estava_transcrevendo_fica_como_estava(fabrica):
    await transcricao_interrompida.destravar_transcricoes_interrompidas()

    projeto = await _projeto(fabrica, "pronto")
    assert projeto.status == StatusProjeto.PRONTO
    assert projeto.erro_msg == ""


def test_o_boot_destrava_as_transcricoes_interrompidas():
    fonte = (Path(__file__).resolve().parents[2] / "app" / "main.py").read_text(encoding="utf-8")
    assert "destravar_transcricoes_interrompidas()" in fonte
