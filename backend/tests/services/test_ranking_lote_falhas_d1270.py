"""O que uma falha numa live não pode fazer com a nota dela nem com o lote (D-1270)."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta

import httpx
import pytest
from app.infrastructure.claude_cli_erros import LimiteDoClaude, erro_do_envelope
from app.infrastructure.youtube_data_api import YoutubeDataApiError
from app.models import LiveCandidata, StatusLiveCandidata
from app.services import ranking_lives, sentimento_do_ranking

from tests.services.test_ranking_lote_de_sentimento_d1270 import (  # noqa: F401
    LIMITE,
    NOTA,
    _avaliada_antes,
    _candidata,
    _envelhecer,
    banco,
    mundo,
)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "resposta",
    [
        {},
        {"score": None, "destaques": []},
        {"score": "nan", "destaques": []},
        {"score": "8/10", "destaques": []},
        {"score": [8], "destaques": []},
        {"score": 8, "destaques": 3},
    ],
)
async def test_resposta_sem_nota_valida_e_chamada_que_falhou(mundo, banco, resposta):  # noqa: F811
    await _avaliada_antes(banco, "v1")
    mundo.responder = lambda vid: dict(resposta) if vid == "v1" else dict(NOTA)

    await ranking_lives.gerar_ranking(forcar_refresh=True)

    v1, v2 = await _candidata(banco, "v1"), await _candidata(banco, "v2")
    assert (v1.sentimento_score, json.loads(v1.sentimento_destaques)) == (8.5, ["nota de antes"])
    assert v1.sentimento_likes == 10  # a marca é a da nota que ficou
    assert v2.sentimento_score == 8.0


@pytest.mark.asyncio
async def test_nota_zero_e_nota(mundo, banco):  # noqa: F811
    mundo.responder = lambda _vid: {"score": 0, "destaques": []}

    await ranking_lives.gerar_ranking()

    v1 = await _candidata(banco, "v1")
    assert v1.sentimento_score == 0.0
    assert v1.sentimento_avaliado_em is not None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "falha", [httpx.ReadTimeout("rede"), YoutubeDataApiError("commentThreads falhou")]
)
async def test_falha_nos_comentarios_de_uma_live_nao_derruba_o_lote(
    mundo,  # noqa: F811
    banco,  # noqa: F811
    monkeypatch,
    falha,
):
    mundo.lives = [f"v{i}" for i in range(10)]
    await _avaliada_antes(banco, "v3")
    comentarios_de_verdade = mundo.comentarios

    async def _comentarios(video_id, **kwargs):
        if video_id == "v3":
            raise falha
        return await comentarios_de_verdade(video_id, **kwargs)

    monkeypatch.setattr(sentimento_do_ranking, "buscar_top_comentarios", _comentarios)

    await asyncio.gather(ranking_lives.gerar_ranking(), ranking_lives.gerar_ranking())

    assert sorted(mundo.chamadas_ao_claude) == sorted(v for v in mundo.lives if v != "v3")
    assert (await _candidata(banco, "v3")).sentimento_score == 8.5
    assert (await _candidata(banco, "v9")).sentimento_score == 8.0


@pytest.mark.asyncio
async def test_live_que_entra_numa_janela_depois_do_limite_mantem_a_nota(
    mundo,  # noqa: F811
    banco,  # noqa: F811
    monkeypatch,
):
    await _avaliada_antes(banco, "v9")
    mundo.responder = lambda _vid: LIMITE
    primeira_janela = mundo.buscar_videos

    async def _buscar(*args, **kwargs):
        if mundo.buscas_no_youtube == 1:
            mundo.lives = ["v1", "v2", "v3", "v9"]
        return await primeira_janela(*args, **kwargs)

    monkeypatch.setattr(ranking_lives, "buscar_videos_do_canal", _buscar)

    await ranking_lives.gerar_ranking(forcar_refresh=True)

    v9 = await _candidata(banco, "v9")
    assert (v9.sentimento_score, v9.sentimento_pendente) == (8.5, True)
    assert mundo.chamadas_ao_claude == ["v1"]


@pytest.mark.asyncio
async def test_pendente_de_um_lote_antigo_nao_encurta_o_lote_completo(mundo, banco):  # noqa: F811
    async with banco() as db:
        db.add(
            LiveCandidata(
                id="cand-velha",
                video_id="velha",
                status=StatusLiveCandidata.PENDENTE,
                sentimento_pendente=True,
                fetched_at=datetime.utcnow() - timedelta(days=40),
            )
        )
        await db.commit()
    await ranking_lives.gerar_ranking(forcar_refresh=True)
    buscas = mundo.buscas_no_youtube

    await _envelhecer(banco, 23)
    await ranking_lives.gerar_ranking()

    assert mundo.buscas_no_youtube == buscas


@pytest.mark.parametrize(
    "aviso",
    [
        "You've reached your Fable limit",
        "You're out of usage credits",
        "You're out of extra usage · resets 3:10pm (America/Sao_Paulo)",
    ],
)
def test_outros_avisos_de_limite_do_cli(aviso):
    erro = erro_do_envelope({"is_error": True, "subtype": "success", "result": aviso})

    assert isinstance(erro, LimiteDoClaude)
    assert not erro.transient
