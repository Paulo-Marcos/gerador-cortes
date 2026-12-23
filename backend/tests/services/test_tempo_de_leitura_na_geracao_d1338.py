"""O plano gerado chega ao banco com tempo de leitura (D-1338, RN-59).

A conta é testada no domínio; aqui, que a gravação a aplica e respeita a cena manual.
"""

from __future__ import annotations

import json

import pytest
import pytest_asyncio
from app.models import Base, Corte, Projeto
from app.services import origem_das_cenas
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

_TEXTO_GRANDE = " ".join(["palavra"] * 20)
_FALA = json.dumps([{"start": 0.0, "end": 60.0, "texto": "a fala do corte"}])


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


async def _gerar(fabrica, manuais: list[dict], fim: float = 14.0) -> list[dict]:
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
                transcricao_final=_FALA,
                cenas_remotion=json.dumps(manuais),
            )
        )
        await db.commit()
    gerada = {"tipo": "enfase", "texto": _TEXTO_GRANDE, "inicio": 10.0, "fim": fim}
    async with fabrica() as db:
        await origem_das_cenas.gravar_cenas_geradas(
            db, "c1", {"formato": "cortes", "cenas": [gerada]}, _FALA, "claude"
        )
    async with fabrica() as db:
        return json.loads((await db.get(Corte, "c1")).cenas_remotion)["cenas"]


@pytest.mark.asyncio
async def test_a_geracao_grava_a_cena_com_tempo_de_ler(fabrica):
    [cena] = await _gerar(fabrica, [])
    assert (cena["inicio"], cena["fim"]) == (10.0, 20.0)


@pytest.mark.asyncio
async def test_a_leitura_para_na_manual_em_vez_de_derrubar_a_cena(fabrica):
    manual = {
        "tipo": "enfase",
        "texto": _TEXTO_GRANDE,
        "inicio": 17.0,
        "fim": 19.0,
        "manual": True,
    }
    da_ia, a_manual = await _gerar(fabrica, [manual])
    assert da_ia["fim"] == 16.0
    assert a_manual == manual


@pytest.mark.asyncio
async def test_a_duracao_longa_da_ia_nao_derruba_a_cena_perto_de_uma_manual(fabrica):
    manual = {"tipo": "enfase", "texto": "À mão", "inicio": 20.0, "fim": 23.0, "manual": True}
    da_ia, a_manual = await _gerar(fabrica, [manual], fim=24.0)
    assert (da_ia["inicio"], da_ia["fim"]) == (10.0, 19.0)
    assert a_manual == manual
