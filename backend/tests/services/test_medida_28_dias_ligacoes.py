"""RN-65: de onde a medida tira o que precisa (a sincronização, o agendamento do short).

O `test_medida_28_dias.py` prepara o banco à mão; aqui os dados chegam pelo caminho
de verdade, para que uma ligação cortada não desligue a medida em silêncio.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest
import pytest_asyncio
from app.infrastructure import youtube_analytics as ya
from app.infrastructure.youtube_medida import ConsultaRecusada, NumerosDoVideo
from app.models import Base, MedidaDos28Dias, PublicacaoShort, YoutubeVideoStat
from app.services import medida_28_dias as svc
from app.services import youtube_stats
from app.services.youtube_stats import YoutubeStatsService
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

AGORA = datetime(2026, 12, 25, 12)
ENVIO = datetime(2026, 9, 1, 15)
SHORT = "abcdefghijk"


class _YouTube:
    def __init__(self):
        self.consultas = []
        self.recusar: set[str] = set()

    def ultimo_dia_completo(self, _hoje):
        return date(2026, 12, 22)

    def numeros(self, consulta):
        self.consultas.append(consulta)
        if self.recusar & set(consulta.video_ids):
            raise ConsultaRecusada("HTTP 400")
        return {v: NumerosDoVideo(100, 80, 7, 3, 41.5) for v in consulta.video_ids}


@pytest.fixture
def youtube(monkeypatch):
    falso = _YouTube()
    monkeypatch.setattr(ya, "carregar_credenciais", lambda: object())
    monkeypatch.setattr(svc, "ClienteDaMedida", lambda _creds: falso)
    return falso


@pytest_asyncio.fixture
async def banco(tmp_path, monkeypatch):
    engine = create_async_engine(f"sqlite+aiosqlite:///{(tmp_path / 'ligacoes.db').as_posix()}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(svc, "AsyncSessionLocal", factory)
    monkeypatch.setattr(youtube_stats, "AsyncSessionLocal", factory)
    yield factory
    await engine.dispose()


async def _gravar(factory, *linhas):
    async with factory() as db, db.begin():
        db.add_all(linhas)


def _video(video_id: str, publicado_em: datetime = ENVIO) -> YoutubeVideoStat:
    return YoutubeVideoStat(
        id=video_id,
        video_id=video_id,
        publicado_em=publicado_em,
        views=500,
        duracao_seg=45.0,
        publico=True,
        sincronizado_em=AGORA,
    )


def _publicacao(plataforma: str, agendado_para: datetime | None) -> PublicacaoShort:
    return PublicacaoShort(
        id=f"{plataforma}-{agendado_para}",
        alvo_id="s1",
        plataforma=plataforma,
        url=f"https://youtu.be/{SHORT}",
        agendado_para=agendado_para,
    )


@pytest.mark.asyncio
async def test_a_sincronizacao_diz_a_medida_quais_videos_sao_publicos(banco, youtube, monkeypatch):
    uploads = [
        ya.VideoUpload("no_ar", "t", 600.0, ENVIO, publico=True),
        ya.VideoUpload("privado", "t", 600.0, ENVIO, publico=False),
    ]
    monkeypatch.setattr(ya, "listar_uploads", lambda _c: ("canal", uploads))
    monkeypatch.setattr(ya, "metricas_lifetime", lambda _c, **_kw: {})
    assert (await YoutubeStatsService.sincronizar())["status"] == "ok"
    await svc.medir_o_que_fechou(AGORA)
    async with banco() as db:
        assert list(await db.scalars(select(MedidaDos28Dias.video_id))) == ["no_ar"]


@pytest.mark.asyncio
async def test_o_short_agendado_conta_da_data_do_youtube_e_nao_da_marcada(banco, youtube):
    marcado = datetime(2026, 9, 11, 18)
    await _gravar(banco, _video(SHORT), _publicacao("youtube_shorts", marcado))
    await svc.medir_o_que_fechou(AGORA)
    [consulta] = youtube.consultas
    assert (consulta.inicio, consulta.fim) == (date(2026, 9, 1), date(2026, 9, 28))


@pytest.mark.asyncio
async def test_o_agendamento_em_outra_rede_nao_muda_a_janela_do_youtube(banco, youtube):
    await _gravar(
        banco,
        _video(SHORT),
        _publicacao("tiktok", datetime(2026, 9, 20)),
        _publicacao("youtube_shorts", None),
    )
    await svc.medir_o_que_fechou(AGORA)
    assert youtube.consultas[0].inicio == date(2026, 9, 1)


@pytest.mark.asyncio
async def test_recusas_no_topo_nao_prendem_os_mais_antigos_para_sempre(banco, youtube):
    recusados = {f"novo{dia}" for dia in (2, 3, 4)}
    await _gravar(banco, _video("antigo", datetime(2026, 3, 1, 15)))
    await _gravar(banco, *[_video(f"novo{d}", datetime(2026, 9, d, 15)) for d in (2, 3, 4)])
    youtube.recusar = recusados
    for dia in range(4):
        await svc.medir_o_que_fechou(AGORA + timedelta(days=dia))
    async with banco() as db:
        antigo = await db.get(MedidaDos28Dias, "antigo")
    assert antigo is not None and antigo.estado == "medido"
