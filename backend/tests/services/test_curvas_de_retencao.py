"""RN-70: a busca das curvas em segundo plano e a leitura que vai à tela. YouTube de mentira."""

from __future__ import annotations

import asyncio
import json
from datetime import date, datetime, timedelta

import pytest
import pytest_asyncio
from app.domain.compartilhado.erros import NaoEncontrado
from app.infrastructure import youtube_analytics as ya
from app.infrastructure.youtube_medida import ClienteDaMedida, ConsultaRecusada
from app.models import Base, CurvaDeRetencao, MedidaDos28Dias, YoutubeVideoStat
from app.services import curvas_de_retencao as svc
from app.services import medida_28_dias, sincronizacao, youtube_stats
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

AGORA = datetime(2026, 12, 25, 12)
DIA = date(2026, 9, 1)
CURVA = tuple(1 - i / 200 for i in range(100))


class _YouTube:
    def __init__(self):
        self.consultas = []
        self.vazios: set[str] = set()
        self.recusar: set[str] = set()

    def curva(self, video_id, inicio, fim):
        self.consultas.append((video_id, inicio, fim))
        if video_id in self.recusar:
            raise ConsultaRecusada("HTTP 400")
        return () if video_id in self.vazios else CURVA

    @property
    def pedidos(self):
        return [video_id for video_id, _, _ in self.consultas]


@pytest.fixture
def youtube(monkeypatch):
    falso = _YouTube()
    monkeypatch.setattr(ya, "carregar_credenciais", lambda: object())
    monkeypatch.setattr(svc, "ClienteDaMedida", lambda _creds: falso)
    return falso


@pytest_asyncio.fixture
async def banco(tmp_path, monkeypatch):
    engine = create_async_engine(f"sqlite+aiosqlite:///{(tmp_path / 'curvas.db').as_posix()}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(svc, "AsyncSessionLocal", factory)
    yield factory
    await engine.dispose()


async def _medido(factory, video_id, dia=DIA, *, views=500, seg=600.0, pontos=None, **stat):
    padrao = {"views": 900, "publico": True, "sincronizado_em": AGORA}
    async with factory() as db, db.begin():
        db.add(
            YoutubeVideoStat(
                id=video_id,
                video_id=video_id,
                titulo=f"Vídeo {video_id}",
                duracao_seg=seg,
                publicado_em=datetime.combine(dia, datetime.min.time()),
                **(padrao | stat),
            )
        )
        db.add(
            MedidaDos28Dias(
                video_id=video_id,
                estado="medido",
                inicio=dia,
                fim=dia + timedelta(days=27),
                duracao_seg=seg,
                views=views + 50,
                views_comparaveis=views,
                retencao_media_pct=40.0,
            )
        )
        if pontos:
            db.add(
                CurvaDeRetencao(video_id=video_id, estado="medido", pontos_json=json.dumps(pontos))
            )


async def _curvas(factory) -> dict[str, CurvaDeRetencao]:
    async with factory() as db:
        return {c.video_id: c for c in await db.scalars(select(CurvaDeRetencao))}


# ── a busca ──────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_busca_uma_vez_na_janela_da_medida(banco, youtube):
    await _medido(banco, "a")
    assert await svc.buscar_as_que_faltam(AGORA) == 1
    assert await svc.buscar_as_que_faltam(AGORA) == 0
    assert youtube.consultas == [("a", date(2026, 9, 1), date(2026, 9, 28))]
    curva = (await _curvas(banco))["a"]
    assert (curva.estado, tuple(json.loads(curva.pontos_json))) == (
        "medido",
        tuple(round(p, 4) for p in CURVA),
    )


@pytest.mark.asyncio
async def test_nao_gasta_consulta_com_pouco_publico_nem_com_quem_saiu_do_ar(banco, youtube):
    await _medido(banco, "pouco", views=99)
    await _medido(banco, "privado", publico=False)
    await _medido(banco, "apagado", sincronizado_em=AGORA - timedelta(days=1))
    await _medido(banco, "bom", views=100)
    await svc.buscar_as_que_faltam(AGORA)
    assert youtube.pedidos == ["bom"]


@pytest.mark.asyncio
async def test_o_historico_entra_aos_poucos_do_mais_novo_ao_mais_antigo(
    banco, youtube, monkeypatch
):
    monkeypatch.setattr(medida_28_dias, "CONSULTAS_POR_RODADA", 2)
    for i in range(4):
        await _medido(banco, f"v{i}", DIA - timedelta(days=i))
    await svc.buscar_as_que_faltam(AGORA)
    assert youtube.pedidos == ["v0", "v1"]
    await svc.buscar_as_que_faltam(AGORA)
    assert sorted(youtube.pedidos) == ["v0", "v1", "v2", "v3"]


@pytest.mark.asyncio
async def test_sem_curva_espera_outro_dia_e_depois_desiste(banco, youtube):
    await _medido(banco, "a")
    youtube.vazios = {"a"}
    await svc.buscar_as_que_faltam(AGORA)
    linha = (await _curvas(banco))["a"]
    assert (linha.estado, linha.tentativas) == ("falhou", 1)
    assert linha.proxima_tentativa_em > AGORA
    await svc.buscar_as_que_faltam(AGORA)
    assert len(youtube.consultas) == 1

    for dia in range(1, 120):
        await svc.buscar_as_que_faltam(AGORA + timedelta(days=dia))
    linha = (await _curvas(banco))["a"]
    assert len(youtube.consultas) == linha.tentativas == 5
    assert linha.proxima_tentativa_em is None


@pytest.mark.asyncio
async def test_a_curva_que_chega_na_segunda_tentativa_fica(banco, youtube):
    await _medido(banco, "a")
    youtube.vazios = {"a"}
    await svc.buscar_as_que_faltam(AGORA)
    youtube.vazios = set()
    await svc.buscar_as_que_faltam(AGORA + timedelta(days=60))
    linha = (await _curvas(banco))["a"]
    assert (linha.estado, linha.motivo_da_falha, linha.proxima_tentativa_em) == ("medido", "", None)


@pytest.mark.asyncio
async def test_recusa_de_um_nao_derruba_os_outros(banco, youtube):
    await _medido(banco, "ruim", DIA)
    await _medido(banco, "bom", DIA - timedelta(days=1))
    youtube.recusar = {"ruim"}
    assert await svc.buscar_as_que_faltam(AGORA) == 1
    curvas = await _curvas(banco)
    assert (curvas["bom"].estado, curvas["ruim"].estado) == ("medido", "falhou")
    assert curvas["ruim"].motivo_da_falha == "HTTP 400"


@pytest.mark.asyncio
async def test_se_o_youtube_recusa_todas_ninguem_perde_tentativa(banco, youtube):
    for i in range(10):
        await _medido(banco, f"v{i}", DIA - timedelta(days=i))
    youtube.recusar = {f"v{i}" for i in range(10)}
    assert await svc.buscar_as_que_faltam(AGORA) == 0
    assert await _curvas(banco) == {}
    assert len(youtube.consultas) == medida_28_dias.RECUSAS_ATE_PARAR


@pytest.mark.asyncio
async def test_com_o_canal_trocado_nao_busca(banco, youtube, monkeypatch):
    await _medido(banco, "a")
    monkeypatch.setattr(sincronizacao, "canal_no_disco", lambda: "outro")
    assert await svc.buscar_as_que_faltam(AGORA) == 0
    assert youtube.consultas == []


@pytest.mark.asyncio
async def test_a_rodada_em_fundo_nao_levanta_e_respeita_o_prazo(monkeypatch):
    async def _cai():
        raise RuntimeError("x")

    async def _dorme():
        await asyncio.sleep(30)

    monkeypatch.setattr(svc, "buscar_as_que_faltam", _cai)
    await svc.buscar_em_fundo()
    monkeypatch.setattr(svc, "buscar_as_que_faltam", _dorme)
    await asyncio.wait_for(svc.buscar_em_fundo(timeout_seg=0.05), timeout=2)


@pytest.mark.asyncio
@pytest.mark.parametrize(("mediu", "chamadas"), [(True, 1), (False, 0)])
async def test_a_sincronizacao_busca_as_curvas_depois_da_medida(monkeypatch, mediu, chamadas):
    feitas = []

    async def _sincronizar():
        return {"status": "ok"}

    async def _medir():
        return mediu

    async def _buscar():
        feitas.append(1)

    monkeypatch.setattr(youtube_stats.YoutubeStatsService, "sincronizar", _sincronizar)
    monkeypatch.setattr(medida_28_dias, "medir_em_fundo", _medir)
    monkeypatch.setattr(svc, "buscar_em_fundo", _buscar)
    await youtube_stats._rodada_em_fundo(5)
    assert len(feitas) == chamadas


@pytest.mark.asyncio
async def test_a_medida_diz_se_a_rodada_chegou_ao_fim(monkeypatch):
    async def _ok():
        return 0

    async def _cai():
        raise ya.YoutubeAnalyticsError("a rede caiu")

    monkeypatch.setattr(medida_28_dias, "medir_o_que_fechou", _ok)
    assert await medida_28_dias.medir_em_fundo() is True
    monkeypatch.setattr(medida_28_dias, "medir_o_que_fechou", _cai)
    assert await medida_28_dias.medir_em_fundo() is False


def test_a_consulta_pede_um_video_e_devolve_os_pontos_em_ordem():
    pedidos = []

    class _Api:
        def reports(self):
            return self

        def query(self, **parametros):
            pedidos.append(parametros)
            return self

        def execute(self):
            return {
                "columnHeaders": [
                    {"name": "elapsedVideoTimeRatio"},
                    {"name": "audienceWatchRatio"},
                ],
                "rows": [[0.02, 0.8], [0.01, 1.1], [0.03, None]],
            }

    cliente = ClienteDaMedida.__new__(ClienteDaMedida)
    cliente._api = _Api()
    assert cliente.curva("abc", date(2026, 9, 1), date(2026, 9, 28)) == (1.1, 0.8)
    [pedido] = pedidos
    assert pedido["filters"] == "video==abc"
    assert (pedido["startDate"], pedido["endDate"]) == ("2026-09-01", "2026-09-28")
    assert (pedido["dimensions"], pedido["metrics"]) == (
        "elapsedVideoTimeRatio",
        "audienceWatchRatio",
    )


# ── a leitura ────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_a_leitura_traz_a_curva_o_normal_e_as_marcas(banco):
    queda = [0.8 if i < 50 else 0.5 for i in range(100)]
    await _medido(banco, "alvo", pontos=queda, views=5000)
    for i in range(1, 21):
        await _medido(banco, f"b{i}", DIA - timedelta(days=i), pontos=[0.6] * 100)
    lida = await svc.ler("alvo")
    assert (lida["estado"], lida["titulo"], lida["tipo"]) == ("pronta", "Vídeo alvo", "corte")
    leitura = lida["leitura"]
    assert (leitura["normal"].base, set(leitura["normal"].pontos)) == (20, {0.6})
    assert (leitura["abertura"].ficaram, leitura["abertura"].normal) == (0.8, 0.6)
    assert [q.variacao for q in leitura["quedas"]] == [-0.3]


@pytest.mark.asyncio
async def test_sem_leitura_a_resposta_diz_por_que(banco, youtube):
    await _medido(banco, "pouco", views=99)
    await _medido(banco, "espera")
    await _medido(banco, "sem", DIA - timedelta(days=1))
    assert (await svc.ler("pouco"))["estado"] == "pouco_publico"
    assert (await svc.ler("espera"))["estado"] == "na_fila"
    youtube.vazios = {"sem"}
    await svc.buscar_as_que_faltam(AGORA)
    sem = await svc.ler("sem")
    assert (sem["estado"], sem["leitura"]) == ("falhou", None)
    assert sem["tenta_de_novo_em"] is not None


@pytest.mark.asyncio
async def test_video_sem_a_medida_nao_tem_curva(banco):
    with pytest.raises(NaoEncontrado):
        await svc.ler("nao-existe")
