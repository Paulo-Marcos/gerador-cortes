"""RN-65: a rodada que mede cada vídeo aos 28 dias. Banco de verdade, YouTube de mentira."""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta

import pytest
import pytest_asyncio
from app.infrastructure import youtube_analytics as ya
from app.infrastructure.youtube_medida import ConsultaRecusada, NumerosDoVideo
from app.models import Base, Corte, MedidaDos28Dias, Projeto, YoutubeVideoStat
from app.services import medida_28_dias as svc
from app.services import youtube_stats
from app.services.youtube_stats import YoutubeStatsService
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

AGORA = datetime(2026, 12, 25, 12)
SYNC = datetime(2026, 12, 25, 11)
NUMEROS = NumerosDoVideo(100, 80, 7, 3, 41.5)


class _YouTube:
    """O cliente da medida: responde NUMEROS a todo vídeo, menos aos de `sem_linha`."""

    def __init__(self):
        self.ultimo_dia: date | None = date(2026, 12, 22)
        self.consultas = []
        self.sem_linha: set[str] = set()
        self.recusar: set[str] = set()
        self.cair_na_consulta = 0

    def ultimo_dia_completo(self, _hoje):
        return self.ultimo_dia

    def numeros(self, consulta):
        self.consultas.append(consulta)
        if len(self.consultas) == self.cair_na_consulta:
            raise ya.YoutubeAnalyticsError("a rede caiu")
        if self.recusar & set(consulta.video_ids):
            raise ConsultaRecusada("HTTP 400")
        return {v: NUMEROS for v in consulta.video_ids if v not in self.sem_linha}


@pytest.fixture
def youtube(monkeypatch):
    falso = _YouTube()
    monkeypatch.setattr(ya, "carregar_credenciais", lambda: object())
    monkeypatch.setattr(svc, "ClienteDaMedida", lambda _creds: falso)
    return falso


@pytest_asyncio.fixture
async def banco(tmp_path, monkeypatch):
    engine = create_async_engine(f"sqlite+aiosqlite:///{(tmp_path / 'medida.db').as_posix()}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(svc, "AsyncSessionLocal", factory)
    monkeypatch.setattr(youtube_stats, "AsyncSessionLocal", factory)
    yield factory
    await engine.dispose()


async def _video(factory, video_id, publicado_em=datetime(2026, 9, 1, 15), **campos):
    padrao = {"views": 500, "duracao_seg": 600.0, "publico": True, "sincronizado_em": SYNC}
    async with factory() as db, db.begin():
        db.add(
            YoutubeVideoStat(
                id=video_id, video_id=video_id, publicado_em=publicado_em, **(padrao | campos)
            )
        )


async def _medidas(factory) -> dict[str, MedidaDos28Dias]:
    async with factory() as db:
        return {m.video_id: m for m in await db.scalars(select(MedidaDos28Dias))}


@pytest.mark.asyncio
async def test_mede_o_video_antigo_com_o_nome_da_metrica_comparavel(banco, youtube):
    await _video(banco, "antigo", datetime(2026, 3, 25, 15))
    await svc.medir_o_que_fechou(AGORA)
    medida = (await _medidas(banco))["antigo"]
    assert medida.estado == "medido"
    assert (medida.inicio, medida.fim) == (date(2026, 3, 25), date(2026, 4, 21))
    assert (medida.views, medida.views_comparaveis) == (100, 80)
    assert medida.metrica_comparavel == "engagedViews"
    assert (medida.curtidas, medida.comentarios, medida.retencao_media_pct) == (7, 3, 41.5)
    assert medida.medido_em == AGORA


@pytest.mark.asyncio
async def test_medido_uma_vez_nem_a_rodada_nem_a_sincronizacao_mudam(banco, youtube, monkeypatch):
    await _video(banco, "v")
    await svc.medir_o_que_fechou(AGORA)

    upload = ya.VideoUpload("v", "novo título", 600.0, datetime(2026, 9, 1, 15), publico=True)
    metrica = ya.VideoMetrica("v", 9999, 1.0, 1.0, 1.0, 1)
    monkeypatch.setattr(ya, "listar_uploads", lambda _c: ("canal", [upload]))
    monkeypatch.setattr(ya, "metricas_lifetime", lambda _c, **_kw: {"v": metrica})
    assert (await YoutubeStatsService.sincronizar())["status"] == "ok"
    await svc.medir_o_que_fechou(AGORA + timedelta(days=1))

    assert len(youtube.consultas) == 1
    assert (await _medidas(banco))["v"].views == 100


@pytest.mark.asyncio
async def test_espera_o_youtube_fechar_o_ultimo_dia_da_janela(banco, youtube):
    # A janela vai até 22/12; hoje é 25, mas o YouTube só processou até 21.
    await _video(banco, "v", datetime(2026, 11, 25, 15))
    youtube.ultimo_dia = date(2026, 12, 21)
    await svc.medir_o_que_fechou(AGORA)
    assert await _medidas(banco) == {}  # ainda não medido = sem linha
    youtube.ultimo_dia = date(2026, 12, 22)
    await svc.medir_o_que_fechou(AGORA)
    assert (await _medidas(banco))["v"].estado == "medido"


@pytest.mark.asyncio
async def test_app_desligado_no_dia_28_mede_na_abertura_seguinte_a_mesma_janela(banco, youtube):
    await _video(banco, "v")
    await svc.medir_o_que_fechou(AGORA)  # quase quatro meses depois
    assert youtube.consultas[0].fim == date(2026, 9, 28)


@pytest.mark.asyncio
async def test_zero_e_diferente_de_falhou(banco, youtube):
    await _video(banco, "ninguem_viu", views=0)
    await _video(banco, "sem_resposta", views=500)
    youtube.sem_linha = {"ninguem_viu", "sem_resposta"}
    await svc.medir_o_que_fechou(AGORA)
    medidas = await _medidas(banco)
    zero, falhou = medidas["ninguem_viu"], medidas["sem_resposta"]
    assert (zero.estado, zero.views, zero.retencao_media_pct) == ("medido", 0, None)
    assert (falhou.estado, falhou.views, falhou.medido_em) == ("falhou", None, None)
    assert falhou.motivo_da_falha


@pytest.mark.asyncio
async def test_a_falha_espaca_as_tentativas_e_para_no_limite(banco, youtube):
    await _video(banco, "v")
    youtube.sem_linha = {"v"}
    for dia in range(60):
        await svc.medir_o_que_fechou(AGORA + timedelta(days=dia))
    assert len(youtube.consultas) == 5
    medida = (await _medidas(banco))["v"]
    assert (medida.estado, medida.proxima_tentativa_em) == ("falhou", None)


@pytest.mark.asyncio
async def test_a_tentativa_que_da_certo_limpa_a_falha(banco, youtube):
    await _video(banco, "v")
    youtube.sem_linha = {"v"}
    await svc.medir_o_que_fechou(AGORA)
    youtube.sem_linha = set()
    await svc.medir_o_que_fechou(AGORA + timedelta(days=1))
    medida = (await _medidas(banco))["v"]
    assert (medida.estado, medida.views, medida.motivo_da_falha) == ("medido", 100, "")


@pytest.mark.asyncio
async def test_apagado_e_agendado_nao_gastam_consulta(banco, youtube):
    await _video(banco, "no_ar")
    await _video(banco, "apagado", sincronizado_em=SYNC - timedelta(days=1))
    await _video(banco, "agendado", publico=False)
    await _video(banco, "nunca_lido", publico=None)
    await svc.medir_o_que_fechou(AGORA)
    assert [c.video_ids for c in youtube.consultas] == [("no_ar",)]


@pytest.mark.asyncio
async def test_o_corte_agendado_conta_da_data_do_youtube_e_nao_da_marcada(banco, youtube):
    # Marcado para o dia 11, mas foi ao ar no dia 1: é o `publishedAt` que diz.
    await _video(banco, "v", datetime(2026, 9, 1, 15))
    async with banco() as db, db.begin():
        db.add(Projeto(id="p", youtube_url="https://youtu.be/x", canal_origem="@teste"))
        db.add(
            Corte(
                id="c",
                projeto_id="p",
                numero=1,
                youtube_video_id="v",
                youtube_scheduled_at="2026-09-11T18:00:00Z",
            )
        )
    await svc.medir_o_que_fechou(AGORA)
    assert (youtube.consultas[0].inicio, youtube.consultas[0].fim) == (
        date(2026, 9, 1),
        date(2026, 9, 28),
    )


@pytest.mark.asyncio
async def test_o_short_guarda_a_duracao_para_ser_separado(banco, youtube):
    await _video(banco, "short", duracao_seg=45.0)
    await svc.medir_o_que_fechou(AGORA)
    assert (await _medidas(banco))["short"].duracao_seg == 45.0


@pytest.mark.asyncio
async def test_o_preenchimento_vai_em_lotes_ate_acabar(banco, youtube, monkeypatch):
    monkeypatch.setattr(svc, "CONSULTAS_POR_RODADA", 2)
    for dia in range(1, 6):
        await _video(banco, f"v{dia}", datetime(2026, 9, dia, 15))
    totais = []
    for _ in range(4):
        await svc.medir_o_que_fechou(AGORA)
        totais.append(len(await _medidas(banco)))
    assert totais == [2, 4, 5, 5]
    assert len(youtube.consultas) == 5


@pytest.mark.asyncio
async def test_a_queda_no_meio_guarda_o_que_ja_mediu_e_nao_culpa_os_videos(banco, youtube):
    for dia in (1, 2, 3):
        await _video(banco, f"v{dia}", datetime(2026, 9, dia, 15))
    youtube.cair_na_consulta = 2
    await svc.medir_em_fundo()  # não levanta
    assert {v: m.estado for v, m in (await _medidas(banco)).items()} == {"v3": "medido"}
    await svc.medir_em_fundo()
    assert set(await _medidas(banco)) == {"v1", "v2", "v3"}


@pytest.mark.asyncio
async def test_uma_consulta_recusada_nao_trava_as_outras(banco, youtube):
    await _video(banco, "ruim", datetime(2026, 9, 2, 15))
    await _video(banco, "bom", datetime(2026, 9, 1, 15))
    youtube.recusar = {"ruim"}
    await svc.medir_o_que_fechou(AGORA)
    assert {v: m.estado for v, m in (await _medidas(banco)).items()} == {
        "ruim": "falhou",
        "bom": "medido",
    }


@pytest.mark.asyncio
async def test_todas_recusadas_para_cedo_e_nao_gasta_tentativa(banco, youtube):
    ids = {f"v{dia}" for dia in range(1, 6)}
    for dia in range(1, 6):
        await _video(banco, f"v{dia}", datetime(2026, 9, dia, 15))
    youtube.recusar = ids
    await svc.medir_o_que_fechou(AGORA)
    assert len(youtube.consultas) == 3
    assert await _medidas(banco) == {}


@pytest.mark.asyncio
async def test_canal_trocado_sem_reiniciar_nao_mede(banco, youtube, monkeypatch):
    await _video(banco, "v")
    monkeypatch.setattr(svc.sincronizacao, "canal_no_disco", lambda: "outro")
    assert await svc.medir_o_que_fechou(AGORA) == 0
    assert youtube.consultas == []


@pytest.mark.asyncio
async def test_sem_nada_a_medir_nem_abre_o_login(banco, monkeypatch):
    await _video(banco, "novo", AGORA - timedelta(days=5))

    def _nao_chamar():
        raise AssertionError("não havia o que medir")

    monkeypatch.setattr(ya, "carregar_credenciais", _nao_chamar)
    assert await svc.medir_o_que_fechou(AGORA) == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(("status", "mediu"), [("ok", 1), ("erro", 0)])
async def test_a_medida_segue_a_sincronizacao_que_deu_certo(monkeypatch, status, mediu):
    chamadas = []

    async def _sincronizar():
        return {"status": status}

    async def _medir():
        chamadas.append(1)

    monkeypatch.setattr(YoutubeStatsService, "sincronizar", staticmethod(_sincronizar))
    monkeypatch.setattr(svc, "medir_em_fundo", _medir)
    await youtube_stats._rodada_em_fundo(1)
    assert len(chamadas) == mediu


@pytest.mark.asyncio
async def test_a_rodada_que_trava_e_cortada_sem_derrubar_quem_chamou(monkeypatch):
    async def _trava():
        await asyncio.sleep(60)

    monkeypatch.setattr(svc, "medir_o_que_fechou", _trava)
    await asyncio.wait_for(svc.medir_em_fundo(timeout_seg=0.05), timeout=2)
