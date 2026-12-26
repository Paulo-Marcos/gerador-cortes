"""RN-56 e RN-69: do roteiro ao aviso no corte, com o vídeo montado de verdade."""

# O parâmetro que pede a fixture tem o nome dela.
# ruff: noqa: F401, F811

from __future__ import annotations

import json
import shutil

import pytest
from app.models import Projeto
from app.routers import sincronia_por_parte as rota_sincronia

from tests.routers.test_gerar_o_video_da_montagem import (
    _cortes,
    _dublar_o_whisper,
    _gerar,
    _tela_pequena,
    api,
    cliente,
    live_pronta,
    raiz,
    sessoes,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="precisa do ffmpeg"),
]


@pytest.mark.asyncio
@pytest.mark.parametrize("live_removida", [False, True])
async def test_a_passagem_da_live_atrasada_avisa_no_corte(
    cliente, sessoes, monkeypatch, live_removida
):
    _dublar_o_whisper(monkeypatch)
    cliente._transport.app.include_router(rota_sincronia.router, prefix="/api/sincronia-por-parte")
    async with sessoes() as db, db.begin():
        p2 = await db.get_one(Projeto, "p2")
        medida = json.loads(p2.sincronia_da_live)
        medida["camadas"]["webcam"] |= {"degraus": [], "atraso_da_live_ms": 700}
        p2.sincronia_da_live = json.dumps(medida)
    if live_removida:
        assert (await cliente.delete("/api/projetos/p2")).status_code == 200

    (corte,) = await _cortes(sessoes, await _gerar(cliente))
    lido = await cliente.get(f"/api/sincronia-por-parte/{corte.id}")
    # A primeira passagem, da outra live, ocupa os 4 s iniciais do vídeo.
    assert lido.json()["webcam_atrasada"] == [
        {"inicio_seg": 4.0, "fim_seg": 8.0, "atraso_ms": 700, "ja_corrige_ms": 0}
    ]
