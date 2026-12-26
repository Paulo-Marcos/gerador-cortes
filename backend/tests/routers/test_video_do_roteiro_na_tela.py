"""RN-69: o que a tela precisa saber do vídeo gerado: em que pé está e se é deste roteiro."""

# O parâmetro que pede a fixture tem o nome dela.
# ruff: noqa: F401, F811

from __future__ import annotations

import json
import shutil

import pytest
from app.infrastructure import emenda_das_passagens
from app.models import Projeto, StatusProjeto
from app.routers import projetos as rota_projetos
from app.services import listagem_de_projetos, progresso_do_projeto, sincronia_da_live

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
        "progresso": 0,
        "passo": "",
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


@pytest.mark.asyncio
async def test_enquanto_monta_a_tela_e_a_biblioteca_dizem_quanto_falta(cliente, sessoes):
    projeto_id = await _gerar(cliente)
    await _mudar(sessoes, projeto_id, status=StatusProjeto.BAIXANDO)
    canal = progresso_do_projeto.abrir(projeto_id)
    try:
        canal.put_nowait({"status": "baixando", "progresso": 42.5, "mensagem": "Montando o vídeo"})
        video = await _video(cliente)
        assert (video["progresso"], video["passo"]) == (42.5, "Montando o vídeo")
        lista = {p["id"]: p for p in await listagem_de_projetos.listar_projetos()}
        assert lista[projeto_id]["progresso_download"] == 42.5
    finally:
        progresso_do_projeto.fechar(projeto_id, canal)


@pytest.mark.asyncio
async def test_diz_antes_de_gerar_quanto_espaco_precisa_e_se_falta(cliente, monkeypatch):
    lida = (await cliente.get("/api/montagens/t1")).json()
    # 8 s de vídeo, a 5 MB por segundo, e 1 GB de folga.
    assert (lida["espaco_preciso"], lida["falta_espaco"]) == (1_040_000_000, False)
    monkeypatch.setattr(emenda_das_passagens, "_livre_no_disco", lambda _p: 1_039_999_999)
    assert (await cliente.get("/api/montagens/t1")).json()["falta_espaco"] is True


def _com_a_webcam_em(x: int) -> str:
    webcam = {"x": x, "y": 0, "w": 400, "h": 300}
    return json.dumps({"compartilhada": {"crop_facecam": webcam}})


@pytest.mark.asyncio
async def test_diz_que_passagens_destoam_do_layout_que_o_video_recebe(cliente, sessoes):
    async def outro_layout() -> list[str]:
        return (await cliente.get("/api/montagens/t1")).json()["outro_layout"]

    assert await outro_layout() == []
    # Uma no layout do canal e outra não: o vídeo segue o do canal, e só a outra destoa.
    await _mudar(sessoes, "p2", layout_youtube_padrao=_com_a_webcam_em(900))
    assert await outro_layout() == ["b"]
    # As duas iguais entre si: o vídeo leva o delas.
    await _mudar(sessoes, "p1", layout_youtube_padrao=_com_a_webcam_em(900))
    assert await outro_layout() == []
    projeto_id = await _gerar(cliente)
    async with sessoes() as db:
        montado = await db.get_one(Projeto, projeto_id)
    assert json.loads(montado.layout_youtube_padrao) == json.loads(_com_a_webcam_em(900))
    # Só o fundo diferente é gosto: o recorte da imagem é o mesmo.
    com_fundo = {**json.loads(_com_a_webcam_em(900)), "fundo": "papel"}
    await _mudar(sessoes, "p2", layout_youtube_padrao=json.dumps(com_fundo))
    assert await outro_layout() == []


@pytest.mark.asyncio
@pytest.mark.parametrize("conclusiva", [True, False])
async def test_a_nova_tentativa_nao_mede_a_live_de_novo(cliente, sessoes, monkeypatch, conclusiva):
    """Medir leva minutos por live. A que não deu sinal também conta como medida."""
    await _mudar(sessoes, "p2", sincronia_da_live=None)
    medidas = []

    async def _medir(video, _layout):
        medidas.append(video.parent.name)
        caixa = await sincronia_da_live._caixa_da_webcam(_layout, video)
        webcam = {"caixa": caixa, "conclusiva": conclusiva, "degraus": []}
        return {"versao": sincronia_da_live.VERSAO, "camadas": {"webcam": webcam}}

    monkeypatch.setattr(sincronia_da_live, "_medir", _medir)
    with monkeypatch.context() as sem_disco:
        sem_disco.setattr(emenda_das_passagens, "_livre_no_disco", lambda _p: 0)
        projeto_id = await _gerar(cliente)
    assert medidas == ["p2"]
    assert (await _video(cliente))["situacao"] == "falhou"

    assert await _gerar(cliente) == projeto_id
    assert medidas == ["p2"]
    assert (await _video(cliente))["situacao"] == "pronto"


@pytest.mark.asyncio
async def test_a_webcam_que_mudou_de_lugar_e_medida_de_novo(cliente, sessoes, monkeypatch):
    await _mudar(sessoes, "p2", sincronia_da_live=None)
    medidas = []

    async def _medir(video, layout):
        medidas.append(video.parent.name)
        caixa = await sincronia_da_live._caixa_da_webcam(layout, video)
        webcam = {"caixa": caixa, "conclusiva": True, "degraus": []}
        return {"versao": sincronia_da_live.VERSAO, "camadas": {"webcam": webcam}}

    monkeypatch.setattr(sincronia_da_live, "_medir", _medir)
    with monkeypatch.context() as sem_disco:
        sem_disco.setattr(emenda_das_passagens, "_livre_no_disco", lambda _p: 0)
        await _gerar(cliente)
    await _mudar(sessoes, "p2", layout_youtube_padrao=_com_a_webcam_em(900))
    await _gerar(cliente)
    assert medidas == ["p2", "p2"]
