"""RN-84 de ponta a ponta: o banco diz o que está ocupado, a agenda enche os próximos dias.

Só o relógio e os bancos são do teste: a rota, a configuração por canal, a leitura
dos horários e o motor são os de verdade.
"""

from __future__ import annotations

import sqlite3
from collections import Counter
from datetime import UTC, datetime, timedelta, timezone

import pytest
import pytest_asyncio
from app.core import channel_paths
from app.domain.publicacao.escalonamento import PADRAO_POR_DESTINO, EscalonamentoInvalido
from app.domain.publicacao.publicacao import Plataforma
from app.models import Base, Corte, Projeto, PublicacaoShort, YoutubeVideoStat
from app.routers import editorial_skills, errors, shorts_lote
from app.services import agenda_youtube_em_voo, registro_do_lote
from app.services import escalonamento_do_lote as svc
from app.services.canal import escalonamento_settings as ajustes
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

FUSO = timezone(timedelta(hours=-3))
SEGUNDA_10H = datetime(2030, 1, 7, 10, 0, tzinfo=FUSO)
VERTICAL, HORIZONTAL = Plataforma.TIKTOK, Plataforma.TIKTOK_HORIZONTAL
ROTA = "/api/editorial-skills/escalonamento"


@pytest_asyncio.fixture
async def banco(monkeypatch, tmp_path):
    monkeypatch.setattr(channel_paths, "settings_db_path", lambda: tmp_path / "settings.db")
    monkeypatch.setattr(channel_paths, "active_channel_root", lambda: tmp_path / "canal-a")
    monkeypatch.setattr(agenda_youtube_em_voo, "_reservas", {})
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


def _alvos(quantos: int, prefixo: str = "novo") -> list[tuple[str, str]]:
    return [("short", f"{prefixo}{n}") for n in range(quantos)]


async def _marcar(banco, plataforma: str, datas: list[str], estado: str = "publicado") -> None:
    async with banco() as db, db.begin():
        for n, data in enumerate(datas):
            quando = datetime.fromisoformat(data).replace(tzinfo=FUSO).astimezone(UTC)
            db.add(
                PublicacaoShort(
                    id=f"{plataforma}-{estado}-{n}-{data}",
                    alvo_id=f"{plataforma}-{n}",
                    plataforma=plataforma,
                    estado=estado,
                    agendado_para=quando.replace(tzinfo=None),
                    # No agendado, "publicado" é a hora em que o robô terminou.
                    publicado_em=datetime(2030, 1, 7, 12, 0),
                )
            )


async def _agenda(quantos: int, *plataformas: Plataforma) -> list[str]:
    linhas = await svc.prever(_alvos(quantos), list(plataformas), agora=SEGUNDA_10H)
    return [linha.agendar_para for linha in linhas]


def _por_dia(datas: list[str]) -> list[int]:
    return [n for _, n in sorted(Counter(d[:10] for d in datas).items())]


async def _fila_de_trinta(banco, plataforma: Plataforma) -> list[str]:
    """Trinta itens no ritmo normal: a fila de hoje, até o décimo dia."""
    horas = PADRAO_POR_DESTINO[plataforma.value].blocos
    datas = [f"2030-01-{dia:02d}T{hora}" for dia in range(7, 17) for hora in horas]
    await _marcar(banco, plataforma.value, datas)
    return datas


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "plataforma",
    [VERTICAL, HORIZONTAL, Plataforma.INSTAGRAM_REELS, Plataforma.YOUTUBE_SHORTS],
)
async def test_fila_longa_poe_os_novos_nos_proximos_dias_em_toda_rede(banco, plataforma):
    marcadas = await _fila_de_trinta(banco, plataforma)

    novas = await _agenda(6, plataforma)

    assert _por_dia(novas) == [2, 2, 2]
    assert novas[0].startswith("2030-01-07")
    assert not set(novas) & set(marcadas)


@pytest.mark.asyncio
async def test_a_fila_que_encolheu_volta_a_agendar_depois_do_ultimo(banco):
    await _marcar(banco, "tiktok", ["2030-01-07T16:00", "2030-01-07T19:00", "2030-01-07T22:00"])

    assert await _agenda(2, VERTICAL) == ["2030-01-08T16:00", "2030-01-08T19:00"]


@pytest.mark.asyncio
async def test_cancelado_com_erro_ou_pulado_nao_ocupa_o_dia(banco):
    await _fila_de_trinta(banco, VERTICAL)
    com_a_fila = await _agenda(6, VERTICAL)
    for estado in ("cancelado", "erro", "pulado"):
        await _marcar(banco, "tiktok", ["2030-01-07T17:00", "2030-01-07T20:00"], estado)

    assert await _agenda(6, VERTICAL) == com_a_fila


@pytest.mark.asyncio
async def test_as_duas_filas_do_tiktok_no_mesmo_lote_nao_se_encostam(banco):
    datas = [datetime.fromisoformat(d) for d in await _agenda(30, VERTICAL, HORIZONTAL)]
    verticais, horizontais = datas[:30], datas[30:]

    assert min(abs(v - h) for v in verticais for h in horizontais) >= timedelta(minutes=30)


@pytest.mark.asyncio
async def test_o_extra_foge_do_que_a_outra_fila_ja_marcou(banco):
    """17:00 seria a extra de segunda; o horizontal marcado à mão às 16:50 a empurra."""
    await _fila_de_trinta(banco, VERTICAL)
    assert "2030-01-07T17:00" in await _agenda(2, VERTICAL)

    await _marcar(banco, "tiktok_horizontal", ["2030-01-07T16:50"])

    novas = [datetime.fromisoformat(d) for d in await _agenda(2, VERTICAL)]
    vizinho = datetime(2030, 1, 7, 16, 50)
    assert min(abs(n - vizinho) for n in novas) >= timedelta(minutes=30)


@pytest.mark.asyncio
async def test_o_que_ja_esta_agendado_nao_muda_de_data(banco):
    """Nem quando a fila cresce, nem quando diminui: só quem entra recebe data."""
    await _fila_de_trinta(banco, VERTICAL)

    async def gravadas():
        async with banco() as db:
            linhas = await db.execute(select(PublicacaoShort.id, PublicacaoShort.agendado_para))
            return sorted(tuple(linha) for linha in linhas)

    antes = await gravadas()
    for dias in (0, 4, 8):
        await svc.prever(_alvos(9), [VERTICAL], agora=SEGUNDA_10H + timedelta(days=dias))
        await svc.descrever_filas(["tiktok"], 9, agora=SEGUNDA_10H + timedelta(days=dias))

    assert await gravadas() == antes


@pytest.mark.asyncio
async def test_desligado_e_o_comportamento_de_antes(banco):
    await _fila_de_trinta(banco, VERTICAL)
    _definir("tiktok", ligado=False)

    assert await _agenda(2, VERTICAL) == ["", ""]


# ─── YouTube longo ──────────────────────────────────────────────────────────


async def _cortes_no_youtube(banco, datas: list[datetime]) -> None:
    # Por extenso, e não o padrão do app: o ritmo normal dos longos pode mudar.
    ajustes.definir_parametros(
        "youtube",
        {
            "blocos": ["12:00", "18:00"],
            "itens_por_bloco": 4,
            "teto_por_dia": 8,
            "intervalo_minimo_min": 15,
            "dias_ativos": list(range(7)),
        },
    )
    async with banco() as db, db.begin():
        db.add(Projeto(id="p1", youtube_url="u"))
        for n, quando in enumerate(datas):
            em_utc = quando.astimezone(UTC)
            texto = em_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
            db.add(Corte(id=f"c{n}", projeto_id="p1", numero=n, youtube_scheduled_at=texto))
            # A sincronização do canal traz o mesmo vídeo: não pode contar duas vezes.
            db.add(
                YoutubeVideoStat(
                    id=f"v{n}",
                    video_id=f"v{n}",
                    corte_id=f"c{n}",
                    publicado_em=em_utc.replace(tzinfo=None),
                )
            )


def _grade_do_youtube(dias: int) -> list[datetime]:
    return [
        datetime(2030, 1, 7 + dia, hora, minuto, tzinfo=FUSO)
        for dia in range(dias)
        for hora in (12, 18)
        for minuto in (0, 15, 30, 45)
    ]


@pytest.mark.asyncio
async def test_o_youtube_longo_acelera_ate_doze_por_dia(banco):
    await _cortes_no_youtube(banco, _grade_do_youtube(7))  # 56 na fila

    linhas = await svc.prever_youtube([("corte", f"n{n}") for n in range(8)], agora=SEGUNDA_10H)

    assert _por_dia([linha.agendar_para for linha in linhas]) == [4, 4]
    [fila] = await svc.descrever_filas(["youtube"], 8, agora=SEGUNDA_10H)
    assert fila.frase.startswith("64 na fila, até dom 13/01. Fila grande: até 12 por dia")


@pytest.mark.asyncio
async def test_o_upload_em_voo_tambem_ocupa_a_vaga(banco):
    await _cortes_no_youtube(banco, _grade_do_youtube(7))
    alvo = [("corte", "n1")]
    [antes] = await svc.prever_youtube(alvo, agora=SEGUNDA_10H)
    em_utc = datetime.fromisoformat(antes.agendar_para).replace(tzinfo=FUSO).astimezone(UTC)

    agenda_youtube_em_voo.reservar("outro", em_utc.isoformat())

    [depois] = await svc.prever_youtube(alvo, agora=SEGUNDA_10H)
    assert depois.agendar_para != antes.agendar_para


# ─── A frase da tela ────────────────────────────────────────────────────────


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("entrando", "grande", "frase"),
    [
        (0, False, "Fila vazia."),
        (4, False, "4 na fila, até ter 08/01, no ritmo normal de 3 por dia."),
        (
            20,
            True,
            "20 na fila, até sex 11/01. Fila grande: até 4 por dia até voltar ao normal "
            "(3 por dia).",
        ),
        (
            53,
            True,
            "50 na fila, até qua 16/01. Fila grande: até 5 por dia até voltar ao normal "
            "(3 por dia). Nem assim cabe na meta de 5 dias. 3 ficam sem data: não cabe nos "
            "10 dias da plataforma.",
        ),
    ],
)
async def test_a_frase_diz_quantos_ate_quando_e_em_que_ritmo(banco, entrando, grande, frase):
    [fila] = await svc.descrever_filas(["tiktok"], entrando, agora=SEGUNDA_10H)

    assert (fila.plataforma, fila.grande, fila.frase) == ("tiktok", grande, frase)


@pytest.mark.asyncio
async def test_a_frase_e_a_agenda_contam_a_mesma_fila(banco):
    await _fila_de_trinta(banco, VERTICAL)
    await _agenda(6, VERTICAL)

    [fila] = await svc.descrever_filas(["tiktok"], 6, agora=SEGUNDA_10H)

    assert fila.grande is True
    assert fila.frase.startswith("36 na fila, até qua 16/01. Fila grande: até 5 por dia")


@pytest.mark.asyncio
async def test_sem_espaco_para_extras_a_frase_nao_promete_aceleracao(banco):
    """Blocos a cada 90 min e extras a 60: não sobra hora no meio, e a tela diz isso."""
    blocos = ["12:00", "13:30", "15:00", "16:30", "18:00", "19:30", "21:00", "22:30"]
    ajustes.definir_parametros(
        "youtube",
        {
            "blocos": blocos,
            "itens_por_bloco": 1,
            "teto_por_dia": 8,
            "intervalo_minimo_min": 90,
            "dias_ativos": list(range(7)),
        },
    )

    linhas = await svc.prever_youtube([("corte", f"n{n}") for n in range(60)], agora=SEGUNDA_10H)
    [fila] = await svc.descrever_filas(["youtube"], 60, agora=SEGUNDA_10H)

    assert max(_por_dia([linha.agendar_para for linha in linhas])) == 8
    assert fila.grande is False
    assert fila.frase == (
        "60 na fila, até seg 14/01. Fila grande, mas não há espaço para horários extras: "
        "segue em 8 por dia."
    )


# ─── A configuração, por canal ──────────────────────────────────────────────


def _definir(destino: str, **mudancas) -> None:
    ajustes.definir_controle_da_fila(
        destino, {**ajustes.resolver_controle_da_fila(destino).como_dict(), **mudancas}
    )


@pytest.fixture
def client(banco) -> TestClient:
    app = FastAPI()
    errors.registrar_tratadores(app)
    app.include_router(editorial_skills.router, prefix="/api/editorial-skills")
    app.include_router(shorts_lote.router, prefix="/api/shorts")
    return TestClient(app)


def _tiktok(resposta) -> dict:
    assert resposta.status_code == 200, resposta.text
    return next(d for d in resposta.json()["destinos"] if d["destino"] == "tiktok")


def test_a_tela_le_grava_e_restaura_o_controle(client):
    padrao = {"ligado": True, "meta_dias": 5, "maximo_por_dia": 5, "intervalo_extra_min": 60}
    assert _tiktok(client.get(ROTA))["fila"] == padrao

    novo = {**padrao, "meta_dias": 7, "ligado": False}
    gravado = _tiktok(client.put(f"{ROTA}/destinos/tiktok/fila", json=novo))
    assert (gravado["fila"], gravado["fila_padrao"]) == (novo, padrao)
    assert gravado["personalizado"] is False, "mexer na fila não personaliza os blocos"

    assert _tiktok(client.post(f"{ROTA}/reset/fila:tiktok"))["fila"] == padrao


def test_grava_so_o_que_difere_do_padrao(client, tmp_path):
    def linhas():
        conn = sqlite3.connect(tmp_path / "settings.db")
        try:
            return conn.execute("SELECT chave, valor FROM escalonamento_publicacao").fetchall()
        finally:
            conn.close()

    _definir("tiktok", meta_dias=7)
    assert linhas() == [("fila:tiktok", '{"meta_dias": 7}')]

    _definir("tiktok", meta_dias=5)
    assert linhas() == []


def test_gravar_os_blocos_nao_desliga_o_controle(client):
    blocos = ajustes.parametros_para_dict(ajustes.resolver_parametros("tiktok"))
    ajustes.definir_parametros("tiktok", {**blocos, "blocos": ["18:00"]})

    assert ajustes.resolver_parametros("tiktok").fila == PADRAO_POR_DESTINO["tiktok"].fila


def test_valor_impossivel_vira_400_e_nao_grava(client):
    ruim = {"ligado": True, "meta_dias": 0, "maximo_por_dia": 5, "intervalo_extra_min": 60}

    resposta = client.put(f"{ROTA}/destinos/tiktok/fila", json=ruim)

    assert resposta.status_code == 400
    assert "meta da fila" in resposta.json()["detail"]
    assert ajustes.resolver_controle_da_fila("tiktok").ritmo.meta_dias == 5


def test_destino_desconhecido_e_recusado(client):
    with pytest.raises(EscalonamentoInvalido, match="desconhecido"):
        ajustes.definir_controle_da_fila("orkut", {})
    assert client.get("/api/shorts/lote/filas?plataformas=orkut").status_code == 404


def test_a_rota_das_filas_aceita_os_shorts_e_o_youtube_longo(client):
    resposta = client.get("/api/shorts/lote/filas?plataformas=tiktok&plataformas=youtube")

    assert resposta.json() == {
        "filas": [
            {"plataforma": "tiktok", "grande": False, "frase": "Fila vazia."},
            {"plataforma": "youtube", "grande": False, "frase": "Fila vazia."},
        ]
    }


def test_a_agenda_traz_a_fila_so_quando_a_tela_pede(client):
    pedido = {"alvos": ["corte:c1", "corte:c2"], "plataformas": ["tiktok", "youtube"]}

    sem = client.post("/api/shorts/lote/agenda", json=pedido).json()
    com = client.post("/api/shorts/lote/agenda", json={**pedido, "com_filas": True}).json()
    avulsa = client.get("/api/shorts/lote/filas?plataformas=tiktok&plataformas=youtube&entrando=2")

    assert sem["filas"] == []
    assert com["itens"] == sem["itens"]
    assert [fila["plataforma"] for fila in com["filas"]] == ["tiktok", "youtube"]
    assert com["filas"] == avulsa.json()["filas"], "a mesma fila, pelas duas rotas"
