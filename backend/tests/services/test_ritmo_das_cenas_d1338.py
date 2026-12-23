"""O ritmo de leitura é do canal: guarda, rota, prompt e geração (D-1338, RN-59)."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
import pytest_asyncio
from app.core import channel_paths
from app.domain.corte.tempo_de_leitura import RITMO_PADRAO, RitmoDeLeitura
from app.models import Base, Corte, Projeto
from app.routers import ritmo_das_cenas as rota
from app.routers.errors import registrar_tratadores
from app.services import cenas_remotion, origem_das_cenas
from app.services.canal import editorial_scaffolds, ritmo_das_cenas
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

_URL = "/api/channels/ativo/ritmo-das-cenas"


@pytest.fixture(autouse=True)
def canal(monkeypatch, tmp_path):
    raiz = tmp_path / "channels" / "meucanal"
    monkeypatch.setattr(channel_paths, "active_channel_root", lambda: raiz)
    monkeypatch.setattr(channel_paths, "settings_db_path", lambda: tmp_path / "settings.db")
    return raiz


@pytest.fixture
def cliente():
    app = FastAPI()
    registrar_tratadores(app)
    app.include_router(rota.router, prefix="/api/channels")
    return TestClient(app)


def test_canal_nunca_configurado_usa_o_padrao():
    assert ritmo_das_cenas.ritmo_do_canal() == RITMO_PADRAO


def test_o_ritmo_e_por_canal(monkeypatch, tmp_path):
    ritmo_das_cenas.gravar_ritmo(200, 10)
    ritmo_das_cenas.gravar_ritmo(210, 9)
    assert ritmo_das_cenas.ritmo_do_canal() == RitmoDeLeitura(210, 9)

    outro = tmp_path / "channels" / "outrocanal"
    monkeypatch.setattr(channel_paths, "active_channel_root", lambda: outro)
    assert ritmo_das_cenas.ritmo_do_canal() == RITMO_PADRAO


def test_a_tela_le_o_padrao_e_os_limites_e_grava(cliente):
    assert cliente.get(_URL).json() == {
        "palavras_por_minuto": 150,
        "tempo_maximo_seg": 15,
        "padrao_palavras_por_minuto": 150,
        "padrao_tempo_maximo_seg": 15,
        "ritmo_minimo": 90,
        "ritmo_maximo": 240,
        "tempo_maximo_menor_seg": 6,
        "tempo_maximo_maior_seg": 30,
        "segundos_para_achar": 2.0,
    }
    resposta = cliente.put(_URL, json={"palavras_por_minuto": 200, "tempo_maximo_seg": 10})
    assert resposta.status_code == 200
    lido = cliente.get(_URL).json()
    assert (lido["palavras_por_minuto"], lido["tempo_maximo_seg"]) == (200, 10)


def test_ritmo_fora_dos_limites_volta_400_e_nao_grava(cliente):
    resposta = cliente.put(_URL, json={"palavras_por_minuto": 500, "tempo_maximo_seg": 15})
    assert resposta.status_code == 400
    assert "90 a 240" in resposta.json()["detail"]
    assert ritmo_das_cenas.ritmo_do_canal() == RITMO_PADRAO


def test_a_rota_esta_no_app():
    from app.main import app

    assert _URL in app.openapi()["paths"]


def test_o_prompt_das_cenas_leva_o_ritmo_do_canal(monkeypatch):
    monkeypatch.setattr(editorial_scaffolds, "resolver_scaffold", lambda chave: "{titulo}")
    ritmo_das_cenas.gravar_ritmo(240, 8)
    corte = SimpleNamespace(
        titulo_proposto="T", tema_central="", resumo="", contextualizacao="", frase_gancho_texto=""
    )
    texto = cenas_remotion._texto_da_parte(corte, [{"start": 0, "end": 1, "texto": "x"}], 0, 1)
    assert "No máximo 20 palavras por cena" in texto


@pytest_asyncio.fixture
async def fabrica():
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    await engine.dispose()


@pytest.mark.asyncio
async def test_a_geracao_usa_o_ritmo_do_canal(fabrica):
    ritmo_das_cenas.gravar_ritmo(240, 8)
    fala = json.dumps([{"start": 0.0, "end": 60.0, "texto": "a fala do corte"}])
    async with fabrica() as db:
        db.add(Projeto(id="p1", youtube_url="u"))
        db.add(
            Corte(
                id="c1",
                projeto_id="p1",
                numero=1,
                inicio_seg=0.0,
                fim_seg=60.0,
                titulo_proposto="Corte",
                transcricao_final=fala,
                cenas_remotion="[]",
            )
        )
        await db.commit()
    gerada = {"tipo": "enfase", "texto": " ".join(["palavra"] * 20), "inicio": 10.0, "fim": 14.0}
    async with fabrica() as db:
        await origem_das_cenas.gravar_cenas_geradas(
            db, "c1", {"formato": "cortes", "cenas": [gerada]}, fala, "claude"
        )
    async with fabrica() as db:
        [cena] = json.loads((await db.get(Corte, "c1")).cenas_remotion)["cenas"]
    # 2 s para achar o card + 20 palavras a 4 por segundo.
    assert (cena["inicio"], cena["fim"]) == (10.0, 17.0)
