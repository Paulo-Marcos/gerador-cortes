"""D-1286, auditoria do PR #534: o que a transcrição no computador não pode fazer.

1. Começar uma segunda transcrição da mesma live enquanto a ingestão já transcreve
   (cerca de 40 minutos numa live longa): eram 80 minutos de CPU, e o canal novo
   tirava a barra da tela do canal que a ingestão segue alimentando.
2. Montar o caminho do vídeo com o id que veio na URL (CodeQL py/path-injection
   #158/#159): o caminho sai do id que o banco devolveu.
"""

import asyncio

import pytest
from app.core import channel_paths
from app.domain.compartilhado.erros import PedidoInvalido
from app.services import progresso_do_projeto, transcricao_em_segundo_plano, trechos_com_legenda
from app.services.ingestao import IngestaoService

from tests.services.test_transcricao_no_computador_d1286 import (  # noqa: F401 — fixtures
    _URL,
    _bloqueada,
    _sem_fala,
    asr,
    fabrica,
    ingestao,
    sincronizados,
)


@pytest.mark.asyncio
async def test_refazer_durante_a_transcricao_da_ingestao_nao_comeca_outra(
    ingestao,  # noqa: F811
    asr,  # noqa: F811
    tmp_path,
    monkeypatch,
):
    # O vídeo já gravado onde o Refazer o procura: sem a trava, ele transcreveria.
    monkeypatch.setattr(channel_paths, "projetos_dir", lambda: tmp_path)
    (tmp_path / "proj-1").mkdir()
    (tmp_path / "proj-1" / "video.mkv").write_bytes(b"mkv")
    asr["soltar"] = asyncio.Event()
    rodando = asyncio.create_task(IngestaoService.processar_projeto("proj-1", _URL))
    while asr["chamadas"] == 0:
        await asyncio.sleep(0)
    canal_da_ingestao = progresso_do_projeto.do_projeto("proj-1")

    comecou = transcricao_em_segundo_plano.iniciar("proj-1", "video.mkv", _bloqueada())
    await asyncio.sleep(0)

    # "Já em curso": quem pediu é mandado acompanhar a barra que já anda.
    assert comecou is True
    assert asr["chamadas"] == 1
    assert progresso_do_projeto.do_projeto("proj-1") is canal_da_ingestao
    asr["soltar"].set()
    await asyncio.wait_for(rodando, 5)


class _IdDaUrl(str):
    """O id como chega pela URL: igual ao do banco no valor, outro objeto."""


@pytest.mark.asyncio
async def test_o_caminho_do_video_sai_do_id_que_o_banco_devolveu(
    fabrica,  # noqa: F811
    asr,  # noqa: F811
    sincronizados,  # noqa: F811
    monkeypatch,
):
    asr["projeto"] = "p1"
    ids: list[str] = []
    iniciar = transcricao_em_segundo_plano.iniciar

    def anotar(projeto_id, arquivo_video_path, motivo):
        ids.append(projeto_id)
        return iniciar(projeto_id, arquivo_video_path, motivo)

    async def extrair(*_a, **_kw):
        raise _sem_fala()

    monkeypatch.setattr(transcricao_em_segundo_plano, "iniciar", anotar)
    monkeypatch.setattr(IngestaoService, "_extrair_legenda", staticmethod(extrair))

    with pytest.raises(PedidoInvalido):
        async with fabrica() as db:
            await trechos_com_legenda.garantir_legenda_com_fala(db, _IdDaUrl("p1"))

    assert ids == ["p1"]
    assert type(ids[0]) is str, "o caminho foi montado com o id da URL"
    await asyncio.wait_for(asyncio.shield(transcricao_em_segundo_plano._em_curso["p1"]), 5)
