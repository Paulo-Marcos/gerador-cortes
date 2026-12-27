"""RN-86: do banco à leitura por dia e hora."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from app.domain.publicacao.desempenho_por_horario import Situacao
from app.domain.publicacao.frente_ao_canal import TipoDeVideo
from app.models import (
    Base,
    Corte,
    MedidaDos28Dias,
    Projeto,
    PublicacaoShort,
    YoutubeVideoStat,
)
from app.services import desempenho_por_horario as svc
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

BRASILIA = timezone(timedelta(hours=-3))
INICIO = datetime(2026, 6, 1)


@pytest_asyncio.fixture
async def db(tmp_path, monkeypatch):
    engine = create_async_engine(f"sqlite+aiosqlite:///{(tmp_path / 'horario.db').as_posix()}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(svc, "AsyncSessionLocal", factory)
    async with factory() as sessao:
        yield sessao
    await engine.dispose()


def _medido(video_id: str, no_ar_utc: datetime, *, estado="medido", duracao=600.0) -> list:
    return [
        YoutubeVideoStat(
            id=video_id, video_id=video_id, publicado_em=no_ar_utc, duracao_seg=duracao
        ),
        MedidaDos28Dias(
            video_id=video_id,
            estado=estado,
            inicio=no_ar_utc.date(),
            fim=no_ar_utc.date() + timedelta(days=27),
            duracao_seg=duracao,
            views_comparaveis=100 if estado == "medido" else None,
        ),
    ]


def _usadas(leitura) -> set[int]:
    return {f.inicio for f in leitura.desempenho.horas if f.resultado.videos}


@pytest.mark.asyncio
async def test_a_hora_e_a_do_canal_e_o_dia_vira_junto(db):
    # 1h UTC de terça é 22h de segunda em Brasília.
    for semana in range(40):
        db.add_all(_medido(f"v{semana}", INICIO + timedelta(weeks=semana, days=1, hours=1)))
    await db.commit()
    leitura = await svc.ler(TipoDeVideo.CORTE, fuso=BRASILIA)
    assert _usadas(leitura) == {22}
    dias = [g for g in leitura.desempenho.dias if g.resultado.videos]
    assert [g.dias_da_semana for g in dias] == [(0,)]


@pytest.mark.asyncio
async def test_corte_e_short_nao_se_misturam_e_a_medida_que_falhou_fica_fora(db):
    for d in range(30):
        db.add_all(_medido(f"c{d}", INICIO + timedelta(days=d, hours=15)))
        db.add_all(_medido(f"s{d}", INICIO + timedelta(days=d, hours=19), duracao=40.0))
    db.add_all(_medido("falhou", INICIO + timedelta(days=29, hours=10), estado="falhou"))
    await db.commit()
    assert _usadas(await svc.ler(TipoDeVideo.CORTE, fuso=BRASILIA)) == {12}
    assert _usadas(await svc.ler(TipoDeVideo.SHORT, fuso=BRASILIA)) == {16}


@pytest.mark.asyncio
async def test_o_que_subiu_sem_agendar_sai_da_conta_e_e_contado(db):
    for d in range(40):
        db.add_all(_medido(f"c{d}", INICIO + timedelta(days=d, hours=15)))
        db.add_all(_medido(f"short-{d:05d}", INICIO + timedelta(days=d, hours=15), duracao=40.0))
    db.add(Projeto(id="p", youtube_url="https://youtu.be/x", canal_origem="@teste"))
    comum = {"projeto_id": "p", "inicio_hms": "00:00:00", "fim_hms": "00:10:00"}
    db.add_all(
        [
            Corte(id="a", numero=1, youtube_video_id="c39", youtube_scheduled_at="", **comum),
            Corte(
                id="b",
                numero=2,
                youtube_video_id="c38",
                youtube_scheduled_at="2026-07-09T15:00:00Z",
                **comum,
            ),
            PublicacaoShort(
                id="q",
                alvo_id="x",
                alvo_tipo="short",
                plataforma="youtube_shorts",
                url="https://youtube.com/shorts/short-00039",
            ),
        ]
    )
    await db.commit()
    cortes = await svc.ler(TipoDeVideo.CORTE, fuso=BRASILIA)
    shorts = await svc.ler(TipoDeVideo.SHORT, fuso=BRASILIA)
    # Os 20 primeiros não têm base anterior.
    assert (cortes.hora_incerta, cortes.desempenho.videos, cortes.desempenho.sem_base) == (
        1,
        19,
        20,
    )
    assert (shorts.hora_incerta, shorts.desempenho.videos) == (1, 19)


@pytest.mark.asyncio
async def test_canal_vazio_devolve_leitura_sem_dado(db):
    leitura = await svc.ler(TipoDeVideo.CORTE, fuso=BRASILIA)
    assert leitura.hora_incerta == 0
    assert {f.resultado.situacao for f in leitura.desempenho.horas} == {Situacao.SEM_DADO}
