"""RN-69: o que a tela precisa saber do vídeo gerado: em que pé está e se é deste roteiro."""

# O parâmetro que pede a fixture tem o nome dela.
# ruff: noqa: F401, F811

from __future__ import annotations

import shutil

import pytest
from app.models import Projeto, StatusProjeto
from app.routers import projetos as rota_projetos
from app.services import listagem_de_projetos

from tests.routers.test_gerar_o_video_da_montagem import (
    _gerar,
    _roteiro,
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


async def _video(cliente) -> dict | None:
    return (await cliente.get("/api/montagens/t1")).json()["video"]


async def _mudar(sessoes, projeto_id: str, **campos) -> None:
    async with sessoes() as db, db.begin():
        projeto = await db.get_one(Projeto, projeto_id)
        for campo, valor in campos.items():
            setattr(projeto, campo, valor)


@pytest.mark.asyncio
async def test_a_montagem_diz_em_que_pe_esta_o_video(cliente, sessoes, raiz):
    assert await _video(cliente) is None
    projeto_id = await _gerar(cliente)
    pronto = {
        "projeto_id": projeto_id,
        "situacao": "pronto",
        "motivo": "",
        "do_roteiro_atual": True,
    }
    assert await _video(cliente) == pronto

    for status in (StatusProjeto.PENDENTE, StatusProjeto.BAIXANDO, StatusProjeto.TRANSCREVENDO):
        await _mudar(sessoes, projeto_id, status=status)
        assert (await _video(cliente))["situacao"] == "montando"
    await _mudar(sessoes, projeto_id, status=StatusProjeto.ERRO, erro_msg="Acabou o disco.")
    assert await _video(cliente) == {**pronto, "situacao": "falhou", "motivo": "Acabou o disco."}

    # O motivo antigo não volta à tela depois de resolvido.
    await _mudar(sessoes, projeto_id, status=StatusProjeto.ANALISADO)
    (raiz / projeto_id / "video.mkv").unlink()
    assert await _video(cliente) == {**pronto, "situacao": "sem_arquivo"}


@pytest.mark.asyncio
async def test_roteiro_mudado_mostra_o_video_anterior_e_voltar_atras_o_reencontra(cliente):
    projeto_id = await _gerar(cliente)
    antes = (await cliente.get("/api/montagens/t1")).json()["itens"]
    invertido = [{"passagem_id": i["passagem_id"]} for i in reversed(antes)]
    gravada = await cliente.put("/api/montagens/t1", json={"itens": invertido})
    assert gravada.json()["video"]["projeto_id"] == projeto_id
    assert gravada.json()["video"]["do_roteiro_atual"] is False

    de_volta = await cliente.put("/api/montagens/t1", json={"itens": invertido[::-1]})
    assert de_volta.json()["video"]["do_roteiro_atual"] is True


@pytest.mark.asyncio
async def test_o_projeto_diz_que_foi_montado_na_lista_e_na_tela_dele(cliente):
    projeto_id = await _gerar(cliente)
    lista = {p["id"]: p for p in await listagem_de_projetos.listar_projetos()}
    assert lista["p1"]["video_montado"] is None
    assert lista[projeto_id]["video_montado"].tema_id == "t1"

    aberto = (await cliente.get(f"/api/projetos/{projeto_id}")).json()
    assert aberto["video_montado"] == {"tema_id": "t1", "sem_correcao": []}
    assert (await cliente.get("/api/projetos/p1")).json()["video_montado"] is None
