"""Duas filas no TikTok: horizontais e shorts, cada uma com o seu ritmo (#572, RN-29).

A fila única espalhava os posts e o conteúdo chegava velho. Aqui nada é trocado
por dublê além dos bancos (um em memória, um em `tmp_path`): a rota, o serviço, a
configuração do canal e o motor são os de verdade, porque o defeito possível é
uma ligação que volte a juntar as filas.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
import pytest_asyncio
from app.core import channel_paths
from app.domain.publicacao.agendamento import Agendamento
from app.domain.publicacao.escalonamento import PADRAO_POR_DESTINO
from app.domain.publicacao.publicacao import Plataforma
from app.domain.publicacao.ritmo_publicacao import EstadoItem
from app.models import Base, PublicacaoShort
from app.routers import editorial_skills, errors, shorts_lote
from app.services import escalonamento_do_lote as svc
from app.services import registro_do_lote
from app.services.canal import escalonamento_settings
from app.services.itens_do_lote import ItemDoLote, Lote, OpcoesDoLote
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

FUSO = timezone(timedelta(hours=-3))
SEGUNDA_10H = datetime(2030, 1, 7, 10, 0, tzinfo=FUSO)
SHORTS = [("short", "s1"), ("short", "s2")]
CORTES = [("corte", "c1"), ("corte", "c2")]
VERTICAL, HORIZONTAL = Plataforma.TIKTOK, Plataforma.TIKTOK_HORIZONTAL
ROTA = "/api/editorial-skills/escalonamento"


@pytest_asyncio.fixture
async def banco(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(channel_paths, "settings_db_path", lambda: tmp_path / "settings.db")
    monkeypatch.setattr(channel_paths, "active_channel_root", lambda: tmp_path / "canal-a")
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(registro_do_lote, "AsyncSessionLocal", factory)
    yield factory
    await engine.dispose()


@pytest.fixture
def client(monkeypatch, tmp_path: Path) -> TestClient:
    """As rotas da tela de Canais e da agenda, com o banco de settings do teste."""
    monkeypatch.setattr(channel_paths, "settings_db_path", lambda: tmp_path / "settings.db")
    monkeypatch.setattr(channel_paths, "active_channel_root", lambda: tmp_path / "canal-a")

    async def _nada_agendado(_plataformas):
        return None

    monkeypatch.setattr(registro_do_lote, "ultimo_agendado", _nada_agendado)
    app = FastAPI()
    errors.registrar_tratadores(app)
    app.include_router(editorial_skills.router, prefix="/api/editorial-skills")
    app.include_router(shorts_lote.router, prefix="/api/shorts")
    return TestClient(app)


def _ritmo(*blocos: str, **mudancas) -> dict:
    base = {
        "blocos": list(blocos),
        "itens_por_bloco": 1,
        "teto_por_dia": len(blocos),
        "intervalo_minimo_min": 60,
        "dias_ativos": list(range(7)),
    }
    return {**base, **mudancas}


async def _registrar(banco, plataforma: Plataforma, estado: EstadoItem, **datas: datetime) -> None:
    async with banco() as db:
        db.add(
            PublicacaoShort(
                id=f"{plataforma.value}-{estado.value}-{len(datas)}-{min(datas.values())}",
                alvo_tipo="corte",
                alvo_id="antigo",
                plataforma=plataforma.value,
                estado=estado.value,
                **{campo: m.astimezone(UTC).replace(tzinfo=None) for campo, m in datas.items()},
            )
        )
        await db.commit()


async def _datas(alvos, plataforma: Plataforma) -> list[str]:
    linhas = await svc.prever(alvos, [plataforma], agora=SEGUNDA_10H)
    return [linha.agendar_para for linha in linhas]


# ─── Duas sequências independentes ──────────────────────────────────────────


@pytest.mark.asyncio
async def test_horizontais_e_shorts_geram_duas_sequencias_independentes(banco):
    linhas = await svc.prever(CORTES, [VERTICAL, HORIZONTAL], agora=SEGUNDA_10H)

    por_fila = {
        p.value: [x.agendar_para for x in linhas if x.plataforma == p.value]
        for p in (VERTICAL, HORIZONTAL)
    }
    assert por_fila == {
        "tiktok": ["2030-01-07T16:00", "2030-01-07T19:00"],
        "tiktok_horizontal": ["2030-01-07T14:30", "2030-01-07T17:30"],
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("ocupada", "livre", "continua", "intocada"),
    [
        (
            VERTICAL,
            HORIZONTAL,
            ["2030-01-10T16:00", "2030-01-10T19:00"],
            ["2030-01-07T14:30", "2030-01-07T17:30"],
        ),
        (
            HORIZONTAL,
            VERTICAL,
            ["2030-01-10T14:30", "2030-01-10T17:30"],
            ["2030-01-07T16:00", "2030-01-07T19:00"],
        ),
    ],
)
async def test_cada_fila_parte_so_do_seu_ultimo_item(banco, ocupada, livre, continua, intocada):
    """O que já estava marcado na fila única conta só para a plataforma dele."""
    fim_da_quarta = datetime(2030, 1, 9, 22, 0, tzinfo=FUSO)
    await _registrar(banco, ocupada, EstadoItem.PUBLICADO, agendado_para=fim_da_quarta)

    assert await _datas(CORTES, ocupada) == continua
    assert await _datas(CORTES, livre) == intocada


@pytest.mark.asyncio
async def test_o_publicado_na_hora_tambem_puxa_so_a_propria_fila(banco):
    publicado = datetime(2030, 1, 7, 15, 0, tzinfo=FUSO)
    await _registrar(banco, HORIZONTAL, EstadoItem.PUBLICADO, publicado_em=publicado)

    # 17:30 fica a menos de 180 min das 15:00: pula para 20:30.
    assert (await _datas(CORTES, HORIZONTAL))[0] == "2030-01-07T20:30"
    assert (await _datas(SHORTS, VERTICAL))[0] == "2030-01-07T16:00"


@pytest.mark.asyncio
async def test_horizontal_cancelado_ou_com_erro_nao_segura_a_vaga(banco):
    quando = datetime(2030, 1, 9, 20, 30, tzinfo=FUSO)
    for estado in (EstadoItem.CANCELADO, EstadoItem.ERRO, EstadoItem.PULADO):
        await _registrar(banco, HORIZONTAL, estado, agendado_para=quando)

    assert (await _datas(CORTES, HORIZONTAL))[0] == "2030-01-07T14:30"


@pytest.mark.asyncio
@pytest.mark.parametrize("estado", [EstadoItem.AGUARDANDO, EstadoItem.SUA_VEZ])
async def test_o_lote_gravado_segura_a_vaga_em_curso_ou_depois_de_reiniciar(banco, estado):
    """A partida vem do banco, não do lote em memória: reiniciar o backend não a perde."""
    lote = Lote(id="l1", criado_em=datetime(2030, 1, 7), opcoes=OpcoesDoLote())
    lote.itens = [
        ItemDoLote(
            registro_id="r1",
            alvo_tipo="corte",
            alvo_id="c0",
            plataforma=HORIZONTAL,
            rotulo="Corte 0",
            estado=estado,
            agendamento=Agendamento(datetime(2030, 1, 7, 17, 30, tzinfo=FUSO)),
        )
    ]
    await registro_do_lote.gravar_itens(lote)

    assert (await _datas(CORTES, HORIZONTAL))[0] == "2030-01-07T20:30"
    assert (await _datas(SHORTS, VERTICAL))[0] == "2030-01-07T16:00"


@pytest.mark.asyncio
async def test_prever_nao_remarca_o_que_ja_esta_agendado(banco):
    for plataforma in (VERTICAL, HORIZONTAL):
        await _registrar(
            banco,
            plataforma,
            EstadoItem.PUBLICADO,
            agendado_para=datetime(2030, 1, 8, 19, 0, tzinfo=FUSO),
        )

    await svc.prever(CORTES, [VERTICAL, HORIZONTAL], agora=SEGUNDA_10H)

    async with banco() as db:
        datas = (await db.execute(select(PublicacaoShort.agendado_para))).scalars().all()
    assert datas == [datetime(2030, 1, 8, 22, 0)] * 2  # 19:00 em GMT-3, em UTC


# ─── O ritmo de cada uma, por canal ─────────────────────────────────────────


@pytest.mark.asyncio
async def test_mudar_o_ritmo_de_uma_fila_nao_mexe_na_outra(banco):
    escalonamento_settings.definir_parametros("tiktok_horizontal", _ritmo("11:00", "12:00"))
    assert await _datas(CORTES, HORIZONTAL) == ["2030-01-07T11:00", "2030-01-07T12:00"]
    assert await _datas(SHORTS, VERTICAL) == ["2030-01-07T16:00", "2030-01-07T19:00"]

    escalonamento_settings.definir_parametros("tiktok", _ritmo("21:00"))
    assert await _datas(SHORTS, VERTICAL) == ["2030-01-07T21:00", "2030-01-08T21:00"]
    assert await _datas(CORTES, HORIZONTAL) == ["2030-01-07T11:00", "2030-01-07T12:00"]


@pytest.mark.asyncio
async def test_canal_que_so_personalizou_os_shorts_segue_o_padrao_nos_horizontais(banco):
    """Sem linha própria vale o padrão do app (RN-10), e nada se grava por ele."""
    descrito = escalonamento_settings.definir_parametros("tiktok", _ritmo("21:00"))

    assert (await _datas(CORTES, HORIZONTAL))[0] == "2030-01-07T14:30"
    personalizado = {d.destino: d.personalizado for d in descrito.destinos}
    assert (personalizado["tiktok"], personalizado["tiktok_horizontal"]) == (True, False)


@pytest.mark.asyncio
async def test_trocar_de_canal_troca_o_ritmo_dos_horizontais(banco, monkeypatch, tmp_path):
    escalonamento_settings.definir_parametros("tiktok_horizontal", _ritmo("11:00"))

    monkeypatch.setattr(channel_paths, "active_channel_root", lambda: tmp_path / "canal-b")

    assert (await _datas(CORTES, HORIZONTAL))[0] == "2030-01-07T14:30"


def test_as_horas_padrao_das_duas_filas_ficam_longe_umas_das_outras():
    def minutos(destino: str) -> list[int]:
        return [int(b[:2]) * 60 + int(b[3:]) for b in PADRAO_POR_DESTINO[destino].blocos]

    folgas = [abs(h - v) for h in minutos("tiktok_horizontal") for v in minutos("tiktok")]
    assert min(folgas) == 90


# ─── A tela de Canais, pela rota ────────────────────────────────────────────


def _destinos(resposta) -> dict[str, dict]:
    assert resposta.status_code == 200, resposta.text
    return {d["destino"]: d for d in resposta.json()["destinos"]}


def _horas_da_agenda(client, plataforma: str) -> set[str]:
    corpo = {"alvos": ["corte:c1", "corte:c2"], "plataformas": [plataforma]}
    itens = client.post("/api/shorts/lote/agenda", json=corpo).json()["itens"]
    horas = {item["agendar_para"][-5:] for item in itens}
    assert len(itens) == 2 and "" not in horas, "a agenda veio sem linha ou sem data"
    return horas


def test_a_tela_recebe_as_duas_filas_com_nomes_diferentes(client):
    destinos = _destinos(client.get(ROTA))

    assert destinos["tiktok"]["rotulo"] == "TikTok (shorts)"
    assert destinos["tiktok_horizontal"]["rotulo"] == "TikTok (horizontal)"


def test_gravar_pela_tela_muda_a_agenda_e_voltar_ao_padrao_desfaz(client):
    novo = _ritmo("11:00", "12:00")

    gravado = _destinos(client.put(f"{ROTA}/destinos/tiktok_horizontal", json=novo))
    assert gravado["tiktok_horizontal"]["parametros"] == novo
    assert gravado["tiktok_horizontal"]["personalizado"] is True
    assert gravado["tiktok"]["personalizado"] is False
    assert _destinos(client.get(ROTA))["tiktok_horizontal"]["parametros"] == novo
    assert _horas_da_agenda(client, "tiktok_horizontal") <= {"11:00", "12:00"}
    assert _horas_da_agenda(client, "tiktok") <= {"16:00", "19:00", "22:00"}

    volta = _destinos(client.post(f"{ROTA}/reset/tiktok_horizontal"))
    assert volta["tiktok_horizontal"]["personalizado"] is False
    assert _horas_da_agenda(client, "tiktok_horizontal") <= {"14:30", "17:30", "20:30"}


def test_o_horizontal_tambem_so_aceita_a_grade_de_cinco_minutos(client):
    resposta = client.put(f"{ROTA}/destinos/tiktok_horizontal", json=_ritmo("18:03"))

    assert resposta.status_code == 400
    assert "5 em 5 minutos" in resposta.json()["detail"]


def test_a_sugestao_de_blocos_vale_para_os_horizontais(client):
    resposta = client.get(f"{ROTA}/destinos/tiktok_horizontal/sugestao")

    assert resposta.json() == {"blocos": ["15:00", "17:40", "20:20"]}
