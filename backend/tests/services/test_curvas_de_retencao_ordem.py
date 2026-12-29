"""RN-70: a ordem da busca com uma rodada de verdade, maior que as pontas da fila."""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest
import pytest_asyncio
from app.infrastructure import youtube_analytics as ya
from app.infrastructure.youtube_medida import ConsultaRecusada
from app.models import Base, CurvaDeRetencao, MedidaDos28Dias, YoutubeVideoStat
from app.services import curvas_de_retencao as svc
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

AGORA = datetime(2026, 12, 25, 12)
VIDEOS = 100


class _YouTube:
    def __init__(self):
        self.pedidos = []
        self.recusar: set[str] = set()

    def curva(self, video_id, _inicio, _fim):
        self.pedidos.append(video_id)
        if video_id in self.recusar:
            raise ConsultaRecusada("HTTP 400")
        return (0.5,) * 100


@pytest.fixture
def youtube(monkeypatch):
    falso = _YouTube()
    monkeypatch.setattr(ya, "carregar_credenciais", lambda: object())
    monkeypatch.setattr(svc, "ClienteDaMedida", lambda _creds: falso)
    return falso


@pytest_asyncio.fixture
async def banco(tmp_path, monkeypatch):
    """`v000` é o mais novo."""
    engine = create_async_engine(f"sqlite+aiosqlite:///{(tmp_path / 'ordem.db').as_posix()}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(svc, "AsyncSessionLocal", factory)
    async with factory() as db, db.begin():
        for i in range(VIDEOS):
            nome, dia = f"v{i:03d}", date(2026, 11, 1) - timedelta(days=i)
            db.add(
                YoutubeVideoStat(
                    id=nome,
                    video_id=nome,
                    publicado_em=datetime.combine(dia, datetime.min.time()),
                    duracao_seg=600.0,
                    publico=True,
                    sincronizado_em=AGORA,
                )
            )
            db.add(
                MedidaDos28Dias(
                    video_id=nome,
                    estado="medido",
                    inicio=dia,
                    fim=dia + timedelta(days=27),
                    duracao_seg=600.0,
                    views_comparaveis=500,
                )
            )
    yield factory
    await engine.dispose()


@pytest.mark.asyncio
async def test_a_rodada_cheia_segue_a_ordem_do_mais_novo_ao_mais_antigo(banco, youtube):
    await svc.buscar_as_que_faltam(AGORA)
    assert youtube.pedidos == [f"v{i:03d}" for i in range(60)]
    await svc.buscar_as_que_faltam(AGORA + timedelta(days=1))
    assert youtube.pedidos == [f"v{i:03d}" for i in range(VIDEOS)]


@pytest.mark.asyncio
async def test_recusas_no_topo_nao_prendem_os_outros_para_sempre(banco, youtube):
    youtube.recusar = {f"v{i:03d}" for i in range(5)}
    assert await svc.buscar_as_que_faltam(AGORA) == 55
    async with banco() as db:
        falhou = await db.scalars(
            select(CurvaDeRetencao.video_id).where(CurvaDeRetencao.estado == "falhou")
        )
        assert set(falhou) == youtube.recusar
