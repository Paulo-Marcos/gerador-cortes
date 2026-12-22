"""D-1323: com o vídeo no disco, a medição da sincronia começa sozinha.

Ela roda em segundo plano: a ingestão não espera por ela, e sem vídeo baixado
não há o que medir.
"""

import asyncio

import pytest
from app.services import sincronia_da_live as sincronia_module
from app.services.ingestao import IngestaoService


@pytest.fixture
def ingestao(monkeypatch):
    medidas: list[str] = []

    async def _medir(projeto_id, **_kw):
        medidas.append(projeto_id)

    async def _nada(*_a, **_kw):
        return None

    async def _transcricao(*_a, **_kw):
        return [{"start": 0.0, "end": 1.0, "text": "oi"}]

    monkeypatch.setattr(sincronia_module, "medir_sincronia_da_live", _medir)
    monkeypatch.setattr(IngestaoService, "_extrair_legenda", _transcricao)
    monkeypatch.setattr(IngestaoService, "_salvar_transcricao", _nada)
    monkeypatch.setattr(IngestaoService, "_atualizar_status", _nada)
    return medidas


async def _deixar_o_fundo_rodar():
    for _ in range(5):
        await asyncio.sleep(0)


@pytest.mark.asyncio
async def test_download_concluido_agenda_a_medicao(monkeypatch, ingestao, tmp_path):
    video = tmp_path / "video.mkv"
    video.write_bytes(b"x")

    async def _baixar(*_a, **_kw):
        return str(video)

    monkeypatch.setattr(IngestaoService, "_baixar_video", _baixar)
    await IngestaoService.processar_projeto("proj-1", "https://youtu.be/abc12345678")
    await _deixar_o_fundo_rodar()
    assert ingestao == ["proj-1"]


@pytest.mark.asyncio
async def test_sem_o_arquivo_no_disco_nao_mede(monkeypatch, ingestao, tmp_path):
    async def _baixar(*_a, **_kw):
        return str(tmp_path / "nao_veio.mkv")

    monkeypatch.setattr(IngestaoService, "_baixar_video", _baixar)
    await IngestaoService.processar_projeto("proj-1", "https://youtu.be/abc12345678")
    await _deixar_o_fundo_rodar()
    assert ingestao == []


@pytest.mark.asyncio
async def test_download_que_falha_nao_mede(monkeypatch, ingestao):
    async def _baixar(*_a, **_kw):
        raise RuntimeError("rede caiu")

    monkeypatch.setattr(IngestaoService, "_baixar_video", _baixar)
    await IngestaoService.processar_projeto("proj-1", "https://youtu.be/abc12345678")
    await _deixar_o_fundo_rodar()
    assert ingestao == []
