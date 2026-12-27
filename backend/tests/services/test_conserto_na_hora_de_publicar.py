"""Publicar espera a IA acertar os capítulos, e o mundo muda nesse meio tempo (RN-74, RN-31)."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest
from app.models import MetadadoCorte
from app.routers import metadados as rotas
from app.services import descricao_do_envio, metadados_em_geracao, validacao_publicacao, youtube
from sqlalchemy import select

from tests.services.test_capitulos_pontuais import (
    _com_descricao,
    _lugares,
    _texto,
    bancada,
    corte,
    ia,
)
from tests.services.test_capitulos_seguem_o_video import _descricao, _final_feito_de, _linhas

__all__ = ["bancada", "corte", "ia"]

_ANTIGA = _texto("00:00 Um", "00:44 Dois", "01:10 Três")
_CERTA = ["00:00 Um", "00:30 Dois", "01:20 Três"]


@pytest.fixture
def envio(corte, monkeypatch):  # noqa: F811
    """O envio de verdade, com o YouTube trocado; o login é o do canal ativo na hora da leitura."""
    api = MagicMock()
    api.canal = "canal-a"
    servico = youtube.YouTubeService
    monkeypatch.setattr(descricao_do_envio, "AsyncSessionLocal", corte.sessoes)
    monkeypatch.setattr(validacao_publicacao, "medir_o_final", AsyncMock(return_value=100.0))
    monkeypatch.setattr(validacao_publicacao, "probe_duracao", AsyncMock(return_value=100.0))
    livre = AsyncMock(return_value={"bloqueado": False})
    monkeypatch.setattr(youtube.trava_de_capa, "conferir_no_youtube", livre)
    monkeypatch.setattr(servico, "_get_credentials", staticmethod(lambda: (api.canal, None)))
    monkeypatch.setattr(youtube, "build", MagicMock(return_value=api))
    monkeypatch.setattr(youtube, "MediaFileUpload", MagicMock())
    monkeypatch.setattr(youtube.youtube_api, "proxima_parte", lambda _r: (None, {"id": "VID"}))
    subir = AsyncMock(side_effect=lambda _s, _c, _e, enviar: enviar())
    monkeypatch.setattr(youtube.envio_unico, "do_corte", subir)
    monkeypatch.setattr(servico, "_por_na_playlist", MagicMock())
    monkeypatch.setattr(youtube.passos, "liberar_arquivos", AsyncMock(return_value=None))
    monkeypatch.setattr(youtube.studio_youtube, "agendar", MagicMock())
    return api


async def _subiu(api) -> dict:
    resposta = await youtube.YouTubeService.upload_video("c1")
    assert resposta["status"] == "ok", resposta
    return api.videos().insert.call_args.kwargs["body"]["snippet"]


async def _antiga_no_corte(bancada) -> None:  # noqa: F811
    await bancada.gerar_bruto()
    await _com_descricao(bancada, _ANTIGA)
    _final_feito_de(bancada, [(1000.0, 1100.0)])


@pytest.mark.asyncio
async def test_trocar_de_canal_durante_o_conserto_nao_muda_a_conta(corte, ia, envio):  # noqa: F811
    await _antiga_no_corte(corte)

    async def trocando():
        envio.canal = "canal-b"
        return _lugares(1, 4, 9)

    ia.respostas = [trocando]
    assert _linhas((await _subiu(envio))["description"]) == _CERTA
    assert youtube.build.call_args.kwargs["credentials"] == "canal-a"


@pytest.mark.asyncio
async def test_publicar_com_um_regerar_em_curso_nao_espera_por_ele(corte, ia, envio):  # noqa: F811
    await _antiga_no_corte(corte)
    with metadados_em_geracao.reservar_ou_recusar("c1"):
        subiu = await asyncio.wait_for(_subiu(envio), 5)
    assert _linhas(subiu["description"]) == [] and ia.pedidos == []
    assert await _descricao(corte) == _ANTIGA


@pytest.mark.asyncio
async def test_o_titulo_e_a_descricao_sobem_da_mesma_leitura(corte, ia, envio):  # noqa: F811
    await _antiga_no_corte(corte)

    async def editando():
        async with corte.sessoes() as db:
            meta = (await db.scalars(select(MetadadoCorte))).one()
            meta.titulo_youtube, meta.tags_youtube = "Título de agora", '["nova"]'
            await db.commit()
        return _lugares(1, 4, 9)

    ia.respostas = [editando]
    subiu = await _subiu(envio)
    assert subiu["title"] == "Título de agora" and subiu["tags"] == ["nova"]
    assert _linhas(subiu["description"]) == _CERTA


@pytest.mark.asyncio
async def test_o_video_refeito_durante_o_conserto_e_medido_de_novo(
    corte,  # noqa: F811
    ia,  # noqa: F811
    envio,
    monkeypatch,
):
    await _antiga_no_corte(corte)

    async def renderizando():
        outro = AsyncMock(return_value=140.0)
        monkeypatch.setattr(validacao_publicacao, "medir_o_final", outro)
        return _lugares(1, 4, 9)

    ia.respostas = [renderizando]
    assert _linhas((await _subiu(envio))["description"]) == []


@pytest.mark.asyncio
async def test_quem_chega_com_o_conserto_em_curso_recebe_o_resultado_dele(corte, ia):  # noqa: F811
    """Com a IA fora do ar, reabrir o corte várias vezes não chama a IA a cada vez."""
    await _antiga_no_corte(corte)

    async def caindo():
        await asyncio.sleep(0.1)
        raise RuntimeError("IA fora do ar")

    ia.respostas = [caindo] * 4
    pedidos = [rotas.consertar_capitulos("c1") for _ in range(4)]
    respostas = await asyncio.gather(*pedidos, return_exceptions=True)
    assert [str(r) for r in respostas] == ["IA fora do ar"] * 4
    assert len(ia.pedidos) == 1


@pytest.mark.asyncio
async def test_abrir_o_corte_com_um_regerar_em_curso_nao_mostra_erro(corte, ia):  # noqa: F811
    await _antiga_no_corte(corte)
    with metadados_em_geracao.reservar_ou_recusar("c1"):
        resposta = await asyncio.wait_for(rotas.consertar_capitulos("c1"), 5)
    assert resposta == {"consertou": False} and ia.pedidos == []
