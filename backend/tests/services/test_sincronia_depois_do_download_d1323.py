"""D-1323: com o vídeo no disco, a medição da sincronia acontece sozinha.

O banco é de verdade e a ingestão roda inteira, porque o defeito que a auditoria
do PR #592 achou morava na junção: a live nova ainda não tem o caminho do vídeo
gravado quando a medição é agendada. Só o yt-dlp e a leitura do vídeo são dublês.
"""

import asyncio
import json
import math
from unittest.mock import AsyncMock

import pytest
from app.domain.projeto.sincronia_da_live import LAG_MAX_QUADROS
from app.models import Projeto
from app.services import sincronia_da_live as servico
from app.services.ingestao import IngestaoService

from tests.services.test_transcricao_no_computador_d1286 import (  # noqa: F401 — fixtures
    _URL,
    fabrica,
)

_CURVA = tuple(
    (1.0 if k == LAG_MAX_QUADROS else 0.0) + 0.05 * math.sin(k * 1.7)
    for k in range(2 * LAG_MAX_QUADROS + 1)
)
_LAYOUT = {
    "compartilhada": {
        "crop_facecam": {"x": 21, "y": 280, "w": 639, "h": 442},
        "crop_tela": {"x": 716, "y": 169, "w": 1095, "h": 669},
    }
}


@pytest.fixture
def videos_medidos(monkeypatch, tmp_path):
    """Os arquivos que a medição leu; o vídeo "baixado" é o da pasta da live."""
    lidos: set[str] = set()

    def medir(video, _instante, _caixa):
        lidos.add(str(video))
        return _CURVA

    async def baixar(*_a, **_kw):
        return str(tmp_path / "p1" / "video.mkv")

    async def extrair(*_a, **_kw):
        return [{"start": 0.0, "end": 1.0, "texto": "oi"}]

    monkeypatch.setattr(servico, "medir_janela", medir)
    monkeypatch.setattr(servico, "probe_resolucao", AsyncMock(return_value=(1280, 720)))
    monkeypatch.setattr(servico, "probe_duracao", AsyncMock(return_value=20 * 60.0))
    monkeypatch.setattr(servico, "_layout_global", lambda: _LAYOUT)
    monkeypatch.setattr(IngestaoService, "_baixar_video", staticmethod(baixar))
    monkeypatch.setattr(IngestaoService, "_extrair_legenda", staticmethod(extrair))
    return lidos


async def _esquecer_o_video(fabrica_do_banco) -> None:
    """A live como ela está no banco antes do primeiro download, ou depois do Limpar."""
    async with fabrica_do_banco() as db, db.begin():
        (await db.get(Projeto, "p1")).arquivo_video_path = ""


async def _esperar_a_medicao() -> None:
    tarefas = [t for t in asyncio.all_tasks() if t.get_name().startswith("sincronia-")]
    await asyncio.wait_for(asyncio.gather(*tarefas), 10)


async def _medida_gravada(fabrica_do_banco) -> dict | None:
    async with fabrica_do_banco() as db:
        gravada = (await db.get(Projeto, "p1")).sincronia_da_live
    return json.loads(gravada) if gravada else None


@pytest.mark.asyncio
async def test_live_nova_termina_o_download_e_fica_medida(
    fabrica,  # noqa: F811
    videos_medidos,
    monkeypatch,
    tmp_path,
):
    await _esquecer_o_video(fabrica)
    legenda_liberada = asyncio.Event()

    async def legenda_demorada(*_a, **_kw):
        await legenda_liberada.wait()
        return [{"start": 0.0, "end": 1.0, "texto": "oi"}]

    monkeypatch.setattr(IngestaoService, "_extrair_legenda", staticmethod(legenda_demorada))
    ingestao = asyncio.create_task(IngestaoService.processar_projeto("p1", _URL))
    try:
        # A medição lê o vídeo enquanto a legenda ainda não chegou.
        async with asyncio.timeout(10):
            while not videos_medidos:
                await asyncio.sleep(0.01)
    finally:
        legenda_liberada.set()
        await ingestao
    await _esperar_a_medicao()

    assert videos_medidos == {str(tmp_path / "p1" / "video.mkv")}
    assert set((await _medida_gravada(fabrica))["camadas"]) == {"webcam", "tela"}


@pytest.mark.asyncio
async def test_live_limpa_e_rebaixada_fica_medida(fabrica, videos_medidos):  # noqa: F811
    await _esquecer_o_video(fabrica)

    await IngestaoService.rebaixar_video("p1")
    await _esperar_a_medicao()

    assert videos_medidos
    assert await _medida_gravada(fabrica)


@pytest.mark.asyncio
async def test_sem_o_arquivo_no_disco_nao_mede(fabrica, videos_medidos, tmp_path):  # noqa: F811
    (tmp_path / "p1" / "video.mkv").unlink()

    await IngestaoService.processar_projeto("p1", _URL)
    await _esperar_a_medicao()

    assert not videos_medidos
    assert await _medida_gravada(fabrica) is None


@pytest.mark.asyncio
async def test_download_que_falha_nao_mede(fabrica, videos_medidos, monkeypatch):  # noqa: F811
    async def cair(*_a, **_kw):
        raise RuntimeError("rede caiu")

    monkeypatch.setattr(IngestaoService, "_baixar_video", staticmethod(cair))

    await IngestaoService.processar_projeto("p1", _URL)
    await _esperar_a_medicao()

    assert not videos_medidos
