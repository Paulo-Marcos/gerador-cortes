"""O render final usa o bruto que o corte mostra, não o arquivo mais novo da pasta (D-1300).

Desde a D-1300 o bruto antigo fica até o novo ser gravado no corte. Uma regeração que
entrega o arquivo mas é recusada ou cancelada antes disso deixa os dois na pasta: o
editor seguia o banco (o antigo) e o render pegava o mais recente (o recusado). O
operador via um bruto e publicava outro, sem aviso.
"""

import asyncio
import os
import time
from unittest.mock import AsyncMock

import pytest
from app.core import channel_paths
from app.services.export import ExportService
from app.services.render import pipeline_render
from app.services.render.pipeline_render_config import ProjetoRenderConfig

from tests.services.test_gerar_bruto_d716 import Esteira

pytestmark = pytest.mark.asyncio


@pytest.fixture
def esteira(monkeypatch, tmp_path):
    esteira = Esteira(monkeypatch, tmp_path)
    esteira.corte.cenas_validadas = True
    monkeypatch.setattr(pipeline_render, "projetos_dir", lambda: tmp_path)
    monkeypatch.setattr(channel_paths, "projetos_dir", lambda: tmp_path)
    monkeypatch.setattr(
        ProjetoRenderConfig, "preparar", classmethod(lambda cls, _projeto, _corte: cls())
    )
    esteira.pasta_do_corte.mkdir(parents=True)
    antigo = esteira.pasta_do_corte / "clip_raw_1.mkv"
    antigo.write_bytes(b"bom")
    ontem = time.time() - 86400
    os.utime(antigo, (ontem, ontem))
    esteira.corte.arquivo_clip_path = "cortes/c1/clip_raw_1.mkv"
    return esteira


async def _bruto_do_render(esteira):
    ctx = await pipeline_render._preparar_contexto(
        esteira.session, "c1", "nenhum", False, "", None, lambda *_a: None, time.time()
    )
    return ctx.clip_raw


async def test_regeracao_recusada_nao_troca_o_bruto_do_render(esteira):
    esteira.duracao_medida = 20.0  # pedidos 60 s: o arquivo saiu, e a geração o recusa

    resultado = await ExportService.gerar_bruto_via_worker("c1")

    assert resultado["status"] == "erro"
    assert len(list(esteira.pasta_do_corte.glob("clip_raw_*.mkv"))) == 2
    assert (await _bruto_do_render(esteira)).name == "clip_raw_1.mkv"


async def test_cancelar_com_o_arquivo_ja_entregue_nao_troca_o_bruto_do_render(esteira, monkeypatch):
    monkeypatch.setattr(
        ExportService, "_aplicar_audio_offset", AsyncMock(side_effect=asyncio.CancelledError)
    )

    with pytest.raises(asyncio.CancelledError):
        await ExportService.gerar_bruto_via_worker("c1")

    assert len(list(esteira.pasta_do_corte.glob("clip_raw_*.mkv"))) == 2
    assert (await _bruto_do_render(esteira)).name == "clip_raw_1.mkv"


async def test_regeracao_pronta_passa_a_ser_o_bruto_do_render(esteira):
    resultado = await ExportService.gerar_bruto_via_worker("c1")

    assert resultado["status"] == "pronto"
    assert str(await _bruto_do_render(esteira)) == resultado["clip_path"]


async def test_caminho_gravado_que_sumiu_cai_no_mais_recente_da_pasta(esteira):
    """A busca pela pasta segue valendo quando o banco aponta para o que não existe (D-157)."""
    esteira.corte.arquivo_clip_path = "cortes/c1/clip_raw_0.mkv"

    assert (await _bruto_do_render(esteira)).name == "clip_raw_1.mkv"
