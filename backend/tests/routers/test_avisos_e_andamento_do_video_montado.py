"""RN-69: o que a auditoria do #703 achou sem teste, ou calado."""

# O parâmetro que pede a fixture tem o nome dela.
# ruff: noqa: F401, F811

from __future__ import annotations

import json
import shutil

import pytest
from app.models import Projeto
from app.services import sincronia_da_live

from tests.routers.test_gerar_o_video_da_montagem import (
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


async def _sem_correcao(cliente, projeto_id: str) -> list[str]:
    projeto = (await cliente.get(f"/api/projetos/{projeto_id}")).json()
    return projeto["video_montado"]["sem_correcao"]


async def _medida_sem_sinal(sessoes) -> None:
    async with sessoes() as db, db.begin():
        p2 = await db.get_one(Projeto, "p2")
        medida = json.loads(p2.sincronia_da_live)
        medida["camadas"]["webcam"]["conclusiva"] = False
        p2.sincronia_da_live = json.dumps(medida)


@pytest.mark.asyncio
async def test_a_live_medida_sem_sinal_entra_no_aviso_da_webcam(cliente, sessoes):
    """Ela sai sem correção como a que não pôde ser medida: a boca precisa de conferência."""
    await _medida_sem_sinal(sessoes)
    assert await _sem_correcao(cliente, await _gerar(cliente)) == ["b"]


@pytest.mark.asyncio
async def test_a_live_sem_sinal_que_saiu_do_app_continua_no_aviso(cliente, sessoes):
    await _medida_sem_sinal(sessoes)
    # A passagem fica com a cópia do vídeo e com o que se sabe da webcam.
    assert (await cliente.delete("/api/projetos/p2")).status_code == 200
    assert await _sem_correcao(cliente, await _gerar(cliente)) == ["b"]


@pytest.mark.asyncio
async def test_roteiro_novo_mostra_o_ultimo_video_do_tema_e_nao_o_primeiro(cliente):
    async def gravar(*ids: str) -> dict:
        corpo = {"itens": [{"passagem_id": i} for i in ids]}
        return (await cliente.put("/api/montagens/t1", json=corpo)).json()["video"]

    primeiro = await _gerar(cliente)
    await gravar("b", "a")
    ultimo = await _gerar(cliente)
    assert ultimo != primeiro

    video = await gravar("a")
    assert (video["projeto_id"], video["do_roteiro_atual"]) == (ultimo, False)
