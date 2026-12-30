"""RN-88: o retângulo da webcam que a prévia do short usa é o do layout do corte."""

# O parâmetro que pede a fixture tem o nome dela.
# ruff: noqa: F401, F811

import pytest
from app.services import sincronia_do_short

from tests.services.test_layout_segue_o_trecho import bancada
from tests.services.test_sincronia_do_short_rn88 import fabrica, fabrica_do_short


@pytest.mark.asyncio
async def test_a_caixa_vem_do_layout_em_fracoes_do_quadro(fabrica):
    await fabrica.marcar()
    await fabrica.b.editar(
        layout_youtube={"compartilhada": {"crop_facecam": {"x": 480, "y": 270, "w": 960, "h": 540}}}
    )
    caixa = (await sincronia_do_short.obter_ajuste("s1"))["caixa_da_webcam"]
    assert caixa == {"x": 0.25, "y": 0.25, "w": 0.5, "h": 0.5}
