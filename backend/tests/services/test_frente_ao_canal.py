"""RN-68: a lista das Análises, do banco à resposta HTTP."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
import pytest_asyncio
from app.domain.publicacao.frente_ao_canal import TipoDeVideo
from app.main import app
from app.models import (
    Base,
    Corte,
    MedidaDos28Dias,
    Projeto,
    PublicacaoShort,
    YoutubeVideoStat,
)
from app.services import frente_ao_canal as svc
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

AGORA = datetime(2026, 12, 25, 20)
SYNC = datetime(2026, 12, 25, 11)


@pytest_asyncio.fixture
async def db(tmp_path, monkeypatch):
    engine = create_async_engine(f"sqlite+aiosqlite:///{(tmp_path / 'frente.db').as_posix()}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(svc, "AsyncSessionLocal", factory)
    async with factory() as sessao:
        yield sessao
    await engine.dispose()


def _video(video_id: str, dias_atras: int, **campos) -> YoutubeVideoStat:
    padrao = {"duracao_seg": 600.0, "publico": True, "sincronizado_em": SYNC, "titulo": video_id}
    return YoutubeVideoStat(
        id=video_id,
        video_id=video_id,
        publicado_em=AGORA - timedelta(days=dias_atras),
        **(padrao | campos),
    )


def _medida(video_id: str, dias_atras: int, **campos) -> MedidaDos28Dias:
    inicio = (AGORA - timedelta(days=dias_atras)).date()
    padrao = {
        "estado": "medido",
        "views": 9999,
        "views_comparaveis": 100,
        "retencao_media_pct": 40.0,
        "duracao_seg": 600.0,
    }
    return MedidaDos28Dias(
        video_id=video_id, inicio=inicio, fim=inicio + timedelta(days=27), **(padrao | campos)
    )


async def _listar(tipo=TipoDeVideo.CORTE, pular=0, limite=30):
    return await svc.listar(tipo, pular=pular, limite=limite, agora=AGORA)


@pytest.mark.asyncio
async def test_compara_pela_contagem_que_nao_mudou_de_regra(db):
    for i in range(20):
        db.add_all([_video(f"b{i}", 60 + i), _medida(f"b{i}", 60 + i)])
    db.add_all([_video("v", 40), _medida("v", 40, views_comparaveis=150, retencao_media_pct=45.0)])
    await db.commit()
    resposta = await _listar()
    primeiro = resposta["videos"][0]
    assert primeiro["video_id"] == "v"
    assert (primeiro["views"].valor, primeiro["views"].diferenca) == (150, 50.0)
    assert primeiro["retencao"].diferenca == 5.0
    assert (resposta["total"], resposta["medidos"], resposta["na_fila"]) == (21, 21, 0)


@pytest.mark.asyncio
async def test_quem_ainda_nao_tem_medida_diz_o_motivo_e_nao_compara(db):
    db.add_all(
        [
            _video("novo", 5),
            _video("quase", 27),
            _video("na_vez", 40),
            _video("ruim", 50),
            _medida(
                "ruim",
                50,
                estado="falhou",
                views_comparaveis=None,
                proxima_tentativa_em=AGORA + timedelta(days=2),
            ),
        ]
    )
    await db.commit()
    resposta = await _listar()
    na_vez, ruim = resposta["videos"]
    assert (resposta["total"], resposta["em_curso"]) == (2, 2)
    assert resposta["proximo_fecha_em"] == AGORA.date()
    assert (na_vez["estado"], na_vez["views"]) == ("na_fila", None)
    assert (ruim["estado"], ruim["views"]) == ("falhou", None)
    assert ruim["tenta_de_novo_em"] == (AGORA + timedelta(days=2)).date()


@pytest.mark.asyncio
async def test_o_que_o_app_publicou_vale_mais_que_a_duracao(db):
    db.add(Projeto(id="p", youtube_url="https://youtu.be/x", canal_origem="@teste"))
    db.add(Corte(id="c", projeto_id="p", numero=1, youtube_video_id="corte_curto"))
    db.add(
        PublicacaoShort(
            id="s", alvo_id="s", plataforma="youtube_shorts", url="https://youtu.be/abcdefghijk"
        )
    )
    db.add_all(
        [
            _video("corte_curto", 33, duracao_seg=120.0),
            _video("abcdefghijk", 34, duracao_seg=200.0),
            # O short leva o título do corte: esse casamento não diz o tipo.
            _video("de_fora", 35, duracao_seg=60.0, corte_id="c", match_por_titulo=True),
        ]
    )
    await db.commit()
    cortes = await _listar()
    shorts = await _listar(TipoDeVideo.SHORT)
    assert [v["video_id"] for v in cortes["videos"]] == ["corte_curto"]
    assert [v["video_id"] for v in shorts["videos"]] == ["abcdefghijk", "de_fora"]
    assert (cortes["tipo_pela_duracao"], shorts["tipo_pela_duracao"]) == (0, 1)


@pytest.mark.asyncio
async def test_o_video_fora_do_ar_some_da_lista_mas_segue_na_base(db):
    for i in range(20):
        fora = {"sincronizado_em": SYNC - timedelta(days=3)}
        db.add_all([_video(f"b{i}", 60 + i, **fora), _medida(f"b{i}", 60 + i)])
    db.add_all([_video("v", 40), _medida("v", 40), _video("oculto", 41, publico=False)])
    await db.commit()
    resposta = await _listar()
    assert [v["video_id"] for v in resposta["videos"]] == ["v"]
    assert resposta["videos"][0]["views"].base == 20


@pytest.mark.asyncio
async def test_a_rota_pagina_e_responde_no_formato_do_contrato(db):
    for i in range(3):
        db.add_all([_video(f"v{i}", 40 + i), _medida(f"v{i}", 40 + i)])
    await db.commit()

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://localhost"
    ) as cliente:
        resposta = await cliente.get("/api/frente-ao-canal", params={"pular": 1, "limite": 1})
        vazio = await cliente.get("/api/frente-ao-canal", params={"tipo": "short"})
        invalido = await cliente.get("/api/frente-ao-canal", params={"tipo": "live"})
    corpo = resposta.json()
    assert (corpo["total"], [v["video_id"] for v in corpo["videos"]]) == (3, ["v1"])
    assert corpo["videos"][0]["views"]["faltam"] == 19
    assert vazio.json()["videos"] == []
    assert invalido.status_code == 422
