"""Dois cantos da RN-76: a troca do vídeo que falha, e o que no palco é só do short."""

import os
from unittest.mock import AsyncMock

import app.services.render.pipeline_render as pr
import pytest
from app.services.render import origem_dos_artefatos
from app.services.render.origem_dos_artefatos import final_ficou_para_tras

from tests.services.test_continuar_so_reaproveita_o_atual import (
    AUTO,
    _trocar_o_bruto,
    bancada,
    comp,
    ilha,
    pronta,
)

__all__ = ["bancada", "ilha", "pronta"]


@pytest.mark.asyncio
async def test_troca_que_falha_nao_cala_o_aviso_de_video_antigo(pronta, monkeypatch):  # noqa: F811
    """O bruto mudou durante o render: o vídeo é o antigo, e mais novo que o bruto novo."""
    await _trocar_o_bruto(pronta)
    os.utime(pronta.final)
    monkeypatch.setattr(pr, "_publicar_video_final", AsyncMock(side_effect=PermissionError))
    with pytest.raises(PermissionError):
        await pronta.render(**AUTO)
    corte = await pronta.b.corte()
    assert final_ficou_para_tras(corte)
    assert origem_dos_artefatos.trechos_do_final(corte) is None, "pode ser o antigo ou o novo"


@pytest.mark.asyncio
async def test_ajuste_do_palco_do_short_nao_refaz_o_corte(pronta, monkeypatch):  # noqa: F811
    componentes = origem_dos_artefatos.palco_componentes
    props = componentes.props_para_palco()
    await pronta.layout(regioes=[comp(10, 20)])
    await pronta.render(**AUTO)
    novo = {**props, "contorno_short": 9, "eco_no_short": True}
    novo["cabecalho"] = {**props["cabecalho"], "posicao_short": {"x": 1, "y": 2}}
    monkeypatch.setattr(componentes, "props_para_palco", lambda: novo)
    await pronta.render(**AUTO)
    assert pronta.rodou == []
