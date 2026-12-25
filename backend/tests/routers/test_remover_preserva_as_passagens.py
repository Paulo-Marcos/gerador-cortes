"""RN-15: "Remover projeto" guarda o vídeo do que foi guardado para um tema, como o Limpar."""

# As fixtures vêm do teste do Limpar, e o parâmetro que as pede tem o nome delas.
# ruff: noqa: F401, F811

from __future__ import annotations

import shutil

import pytest
from app.infrastructure import video_da_passagem
from app.models import Corte, Projeto

# As mesmas peças do Limpar: banco em arquivo, live de um minuto e ffmpeg de verdade.
from tests.routers.test_limpar_preserva_as_passagens import (
    _DURACAO,
    _VIDEO,
    _bordas,
    _copias,
    _limpar,
    _nada_saiu,
    _passagem,
    _semear,
    api,
    live_pronta,
    raiz,
    sessoes,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="precisa do ffmpeg"),
]


async def _remover(api):
    return await api.delete("/api/projetos/p1")


async def _existe(sessoes) -> bool:
    async with sessoes() as db:
        return await db.get(Projeto, "p1") is not None


async def _prever(api) -> dict:
    resposta = await api.get("/api/temas/passagens-da-live/p1")
    assert resposta.status_code == 200
    return resposta.json()


async def _baixar_de_novo(sessoes, raiz, live) -> None:
    (raiz / "p2").mkdir()
    (raiz / "p2" / "video.mkv").write_bytes(live)
    async with sessoes() as db, db.begin():
        url = f"https://www.youtube.com/watch?v={_VIDEO}"
        db.add(Projeto(id="p2", youtube_url=url, duracao_segundos=_DURACAO))
        db.add(Corte(id="c2", projeto_id="p2", numero=1, inicio_seg=0, fim_seg=_DURACAO))


@pytest.mark.asyncio
async def test_o_projeto_sai_e_a_passagem_fica_igual_e_com_o_video(api, sessoes, raiz):
    await _semear(sessoes, _passagem("a", 23.4, 31.7))
    antes = (await api.get("/api/temas/passagens")).json()["passagens"]

    assert (await _remover(api)).status_code == 200

    assert not await _existe(sessoes)
    assert not (raiz / "p1").exists()
    copia = video_da_passagem.caminho(_VIDEO, 23.4, 31.7)
    for trilha in ("v:0", "a:0"):
        primeiro, ultimo = _bordas(copia, trilha)
        assert primeiro <= 23.4
        assert ultimo >= 31.7
    # Link, data, fala, tempos e anotação: nada dela vinha do projeto.
    pagina = (await api.get("/api/temas/passagens")).json()
    assert pagina["passagens"] == antes
    assert pagina["espaco_dos_videos_mb"] == round(copia.stat().st_size / 1_000_000, 1)


@pytest.mark.asyncio
async def test_copia_que_falha_nao_remove_nada_e_diz_por_que(
    api,
    sessoes,
    raiz,
    live_pronta,
    monkeypatch,
):
    await _semear(sessoes, _passagem("a", 5.0, 9.0), _passagem("b", 30.0, 45.0))
    de_verdade = video_da_passagem._comando
    monkeypatch.setattr(
        video_da_passagem,
        "_comando",
        lambda original, saida, inicio, fim: de_verdade(
            original, saida, inicio, fim if inicio == 5.0 else fim - 5
        ),
    )

    resposta = await _remover(api)

    assert resposta.status_code == 400
    motivo = resposta.json()["detail"]
    assert motivo.startswith("Nada foi apagado")
    assert "limpar" not in motivo  # o gesto aqui é outro
    assert _nada_saiu(raiz, live_pronta)
    assert await _existe(sessoes)


@pytest.mark.asyncio
async def test_a_copia_do_limpar_nao_e_refeita_nem_sai_com_a_pasta(api, sessoes, raiz):
    await _semear(sessoes, _passagem("a", 5.0, 9.0))
    await _limpar(api)
    (copia,) = _copias(raiz)
    antes = copia.stat()

    assert (await _remover(api)).status_code == 200

    assert _copias(raiz) == [copia]
    assert (copia.stat().st_mtime_ns, copia.stat().st_size) == (antes.st_mtime_ns, antes.st_size)


@pytest.mark.asyncio
async def test_sem_passagem_remove_como_antes(api, sessoes, raiz):
    assert await _prever(api) == {"com_video": 0, "sem_video": 0, "espaco_mb": 0}
    assert (await _remover(api)).status_code == 200
    assert not (raiz / "p1").exists()
    assert not (raiz / "_passagens").exists()


@pytest.mark.asyncio
async def test_a_previsao_diz_quantas_ficam_e_quanto_ocupam(api, sessoes, raiz, monkeypatch):
    video = raiz / "p1" / "video.mkv"
    await _semear(sessoes, _passagem("a", 0.0, 15.0), _passagem("b", 30.0, 45.0))
    # Metade da live guardada: metade do tamanho dela. O arquivo do teste é pequeno demais
    # para aparecer em MB, então cresce no fim, onde o leitor de mkv não olha.
    with video.open("ab") as aberto:
        aberto.truncate(40_000_000)
    previsao = await _prever(api)
    assert (previsao["com_video"], previsao["sem_video"]) == (2, 0)
    assert previsao["espaco_mb"] == pytest.approx(20, abs=0.2)
    assert not (raiz / "_passagens").exists()

    video.unlink()
    assert await _prever(api) == {"com_video": 0, "sem_video": 2, "espaco_mb": 0}


@pytest.mark.asyncio
async def test_a_previsao_mede_a_copia_que_ja_existe(api, sessoes, raiz):
    await _semear(sessoes, _passagem("a", 5.0, 9.0), _passagem("b", 30.0, 35.0))
    copia = video_da_passagem.caminho(_VIDEO, 5.0, 9.0)
    copia.parent.mkdir()
    copia.write_bytes(b"x" * 3_000_000)
    (raiz / "p1" / "video.mkv").unlink()
    assert await _prever(api) == {"com_video": 1, "sem_video": 1, "espaco_mb": 3.0}


@pytest.mark.asyncio
async def test_baixar_a_live_de_novo_reencontra_as_passagens_sem_duplicar(
    api,
    sessoes,
    raiz,
    live_pronta,
):
    await _semear(sessoes, _passagem("a", 5.0, 9.0))
    await _remover(api)
    (copia,) = _copias(raiz)
    gravada = copia.stat().st_mtime_ns
    await _baixar_de_novo(sessoes, raiz, live_pronta)

    do_corte = (await api.get("/api/temas/passagens-do-corte/c2")).json()["passagens"]
    assert [p["id"] for p in do_corte] == ["a"]
    corpo = {"tema": "platao", "inicio_seg": 5.0, "fim_seg": 9.0}
    repetida = (await api.post("/api/temas/passagens-do-corte/c2", json=corpo)).json()
    assert (repetida["ja_guardada"], repetida["passagem"]["id"]) == (True, "a")

    assert (await api.delete("/api/projetos/p2")).status_code == 200
    assert len((await api.get("/api/temas/passagens")).json()["passagens"]) == 1
    assert _copias(raiz) == [copia]
    assert copia.stat().st_mtime_ns == gravada
