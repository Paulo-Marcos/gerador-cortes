"""RN-86: a sugestão por rede, do banco à resposta HTTP."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import pytest
import pytest_asyncio
from app.core import channel_paths
from app.domain.publicacao.escalonamento import PADRAO_DO_PUBLICO
from app.models import (
    Base,
    LeituraDoReel,
    MedidaDos28Dias,
    ReelDoInstagram,
    YoutubeVideoStat,
)
from app.routers import editorial_skills, errors
from app.services import (
    conta_do_destino,
    desempenho_dos_reels,
    desempenho_por_horario,
    sincronizacao,
)
from app.services.canal import escalonamento_settings
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

RAIZ = "/api/editorial-skills/escalonamento"
LONGOS = ["12:00", "13:30", "15:00", "16:30", "18:00", "19:30", "21:00", "22:30"]
# Meio-dia UTC evita que o fuso da máquina mude o dia do vídeo.
INICIO = datetime(2026, 6, 1, 12)


@pytest_asyncio.fixture
async def fabrica(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(channel_paths, "settings_db_path", lambda: tmp_path / "settings.db")
    monkeypatch.setattr(channel_paths, "active_channel_root", lambda: tmp_path / "canal-teste")
    engine = create_async_engine(f"sqlite+aiosqlite:///{(tmp_path / 'projetos.db').as_posix()}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    fabrica = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(desempenho_por_horario, "AsyncSessionLocal", fabrica)
    monkeypatch.setattr(desempenho_dos_reels, "AsyncSessionLocal", fabrica)
    monkeypatch.setattr(sincronizacao, "canal_no_disco", lambda: "teste")
    monkeypatch.setattr(sincronizacao, "canal_do_processo", lambda: "teste")
    yield fabrica
    await engine.dispose()


@pytest_asyncio.fixture
async def client(fabrica):
    app = FastAPI()
    errors.registrar_tratadores(app)
    app.include_router(editorial_skills.router, prefix="/api/editorial-skills")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://app") as http:
        yield http


async def _sugestoes(client) -> dict[str, dict]:
    resposta = await client.get(f"{RAIZ}/sugestoes")
    assert resposta.status_code == 200, resposta.text
    return {d["destino"]: d for d in resposta.json()["destinos"]}


def _gravar_grade() -> None:
    escalonamento_settings.definir_referencia(
        [escalonamento_settings.faixa_para_dict(f) for f in PADRAO_DO_PUBLICO]
    )


@pytest.mark.asyncio
async def test_canal_sem_nada_usa_a_grade_de_fabrica_no_youtube_e_o_estudo_nas_outras(client):
    redes = await _sugestoes(client)
    assert len(redes) == 5
    assert {nome: r["origem"] for nome, r in redes.items()} == {
        "youtube": "grade_padrao",
        "youtube_shorts": "grade_padrao",
        "tiktok": "estudos",
        "tiktok_horizontal": "estudos",
        "instagram_reels": "estudos",
    }
    assert redes["youtube"]["parametros"]["blocos"] == LONGOS
    assert all(r["estudo"]["url"] and r["estudo"]["lido_em"] for r in redes.values())
    assert redes["youtube"]["canal"]["videos"] == 0
    assert redes["tiktok"]["canal"] is None


@pytest.mark.asyncio
async def test_com_a_grade_gravada_os_longos_se_espalham_de_90_em_90(client):
    _gravar_grade()
    redes = await _sugestoes(client)
    assert {r["origem"] for r in redes.values()} == {"grade"}
    assert redes["youtube"]["parametros"] == {
        "blocos": LONGOS,
        "itens_por_bloco": 1,
        "teto_por_dia": 8,
        "intervalo_minimo_min": 90,
        "dias_ativos": [0, 1, 2, 3, 4, 5, 6],
    }
    aproximadas = {nome for nome, r in redes.items() if r["grade_aproximada"]}
    assert aproximadas == {"tiktok", "tiktok_horizontal", "instagram_reels"}


@pytest.mark.asyncio
async def test_a_sugestao_de_cada_rede_e_aceita_pelo_salvar_e_ver_nao_grava(client):
    _gravar_grade()
    antes = (await client.get(RAIZ)).json()
    redes = await _sugestoes(client)
    assert (await client.get(RAIZ)).json() == antes
    for destino, rede in redes.items():
        resposta = await client.put(f"{RAIZ}/destinos/{destino}", json=rede["parametros"])
        assert resposta.status_code == 200, resposta.text


@pytest.mark.asyncio
async def test_aceitar_uma_fila_do_tiktok_afasta_a_sugestao_da_outra(client):
    _gravar_grade()
    vertical = (await _sugestoes(client))["tiktok"]["parametros"]
    await client.put(f"{RAIZ}/destinos/tiktok", json=vertical)
    horizontal = (await _sugestoes(client))["tiktok_horizontal"]["parametros"]

    def minutos(blocos):
        return [int(b[:2]) * 60 + int(b[3:]) for b in blocos]

    juntos = [
        abs(a - b) for a in minutos(vertical["blocos"]) for b in minutos(horizontal["blocos"])
    ]
    assert min(juntos) >= 60


@pytest.mark.asyncio
async def test_o_desempenho_do_canal_manda_quando_conclui_e_aparece_na_resposta(client, fabrica):
    async with fabrica() as db:
        for d in range(80):
            for hora, views in ((0, 100), (6, 300)):
                no_ar = INICIO + timedelta(days=d, hours=hora)
                video = f"v{d}-{hora}"
                db.add(
                    YoutubeVideoStat(
                        id=video, video_id=video, publicado_em=no_ar, duracao_seg=600.0
                    )
                )
                db.add(
                    MedidaDos28Dias(
                        video_id=video,
                        estado="medido",
                        inicio=no_ar.date(),
                        fim=no_ar.date() + timedelta(days=27),
                        duracao_seg=600.0,
                        views_comparaveis=views + d % 5,
                    )
                )
        await db.commit()
    redes = await _sugestoes(client)
    longo = redes["youtube"]
    acima = [h for h in longo["canal"]["horas"] if h["resultado"]["situacao"] == "acima"]
    assert longo["origem"] == "canal"
    assert len(acima) == 1
    assert acima[0]["resultado"]["diferenca"] > 0
    assert any(int(b[:2]) == acima[0]["inicio"] for b in longo["parametros"]["blocos"])
    assert redes["youtube_shorts"]["origem"] == "grade_padrao"


@pytest.mark.asyncio
async def test_os_reels_medidos_mandam_na_sugestao_do_instagram(client, fabrica, monkeypatch):
    monkeypatch.setattr(conta_do_destino, "conta_gravada", lambda destino: "1784")
    async with fabrica() as db, db.begin():
        for d in range(80):
            for hora, views in ((0, 100), (6, 300)):
                no_ar = INICIO + timedelta(days=d, hours=hora)
                midia = f"r{d}-{hora}"
                db.add(ReelDoInstagram(midia_id=midia, conta_id="1784", publicado_em=no_ar))
                db.add_all(
                    LeituraDoReel(
                        midia_id=midia, lido_em=no_ar + timedelta(days=n), views=views + d % 5
                    )
                    for n in (6, 8)
                )
    rede = (await _sugestoes(client))["instagram_reels"]
    assert rede["origem"] == "canal"
    assert (rede["canal"]["videos"], rede["canal"]["dias_da_medida"]) == (140, 7)
    # A grade do público continua sendo a do YouTube.
    assert rede["grade_aproximada"] is True


@pytest.mark.asyncio
async def test_diz_ate_onde_a_fila_grande_sobe_hoje_e_com_a_sugestao(client):
    redes = await _sugestoes(client)
    # Blocos dos longos a cada 90 min não deixam vaga para extras a 60 (RN-84).
    assert {n: (r["maximo_hoje"], r["maximo_sugerido"]) for n, r in redes.items()} == {
        "youtube": (12, 8),
        "youtube_shorts": (5, 5),
        "tiktok": (5, 5),
        "tiktok_horizontal": (5, 5),
        "instagram_reels": (5, 5),
    }
    fila = (await client.get(RAIZ)).json()["destinos"][0]["fila"]
    await client.put(f"{RAIZ}/destinos/youtube/fila", json={**fila, "ligado": False})
    longos = (await _sugestoes(client))["youtube"]
    assert (longos["maximo_hoje"], longos["maximo_sugerido"]) == (None, None)


@pytest.mark.asyncio
async def test_canal_trocado_sem_reiniciar_nao_mistura_os_dois(client, monkeypatch):
    monkeypatch.setattr(sincronizacao, "canal_no_disco", lambda: "outro")
    resposta = await client.get(f"{RAIZ}/sugestoes")
    assert resposta.status_code == 400
    assert "Reinicie o app" in resposta.json()["detail"]


async def _definir(client, destino, blocos, itens, intervalo):
    corpo = {
        "blocos": blocos,
        "itens_por_bloco": itens,
        "teto_por_dia": len(blocos) * itens,
        "intervalo_minimo_min": intervalo,
        "dias_ativos": [0, 1, 2, 3, 4, 5, 6],
    }
    resposta = await client.put(f"{RAIZ}/destinos/{destino}", json=corpo)
    assert resposta.status_code == 200, resposta.text


@pytest.mark.asyncio
async def test_a_outra_fila_do_tiktok_conta_no_limite_da_fila_grande(client):
    # De 55 em 55 min na janela forte, a horizontal não deixa vaga a 30 min dela.
    await _definir(client, "tiktok_horizontal", ["12:00"], 12, 55)
    vertical = (await _sugestoes(client))["tiktok"]
    assert vertical["maximo_hoje"] < 5


@pytest.mark.asyncio
async def test_sem_hora_livre_a_rede_fica_sem_sugestao(client):
    await _definir(client, "tiktok_horizontal", ["00:00"], 24, 60)
    redes = await _sugestoes(client)
    assert "tiktok" not in redes
    assert "tiktok_horizontal" in redes
