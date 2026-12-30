"""RN-88: o short não corrige de novo o que o bruto já corrigiu, do registro ao plano."""

import json

import pytest
from app.infrastructure import trechos_do_bruto
from app.infrastructure.trechos_do_bruto import SincroniaAplicada
from app.models import Corte, Projeto
from app.services import sincronia_do_short

from tests.services.test_layout_segue_o_trecho import bancada  # noqa: F401 — fixture
from tests.services.test_short_segue_o_trecho import fabrica as fabrica_do_short  # noqa: F401
from tests.services.test_sincronia_do_short_rn88 import fabrica  # noqa: F401
from tests.services.test_webcam_atrasada_a_live_toda import _da_live


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("no_registro", "situacao", "falta_ms"),
    [([700], "ja_no_bruto", 0), ([500], "corrige", 200), (None, "corrige", 700)],
)
async def test_o_short_so_corrige_o_que_faltou(fabrica, no_registro, situacao, falta_ms):  # noqa: F811
    bruto = fabrica.b.projetos / "p1" / "bruto.mkv"
    async with fabrica.b.sessoes() as db, db.begin():
        (await db.get_one(Corte, "c1")).arquivo_clip_path = "/storage/projetos/p1/bruto.mkv"
        (await db.get_one(Projeto, "p1")).sincronia_da_live = json.dumps(_da_live(700))
    bruto.parent.mkdir(parents=True, exist_ok=True)
    bruto.write_bytes(b"x")
    aplicada = SincroniaAplicada([], [[1000.0, 1030.0]], no_registro)
    trechos_do_bruto.gravar(bruto, [(1000.0, 1030.0)], 0, aplicada)
    await fabrica.marcar((5, 25))

    automatico = (await sincronia_do_short.obter_ajuste("s1"))["automatico"]
    assert (automatico["situacao"], automatico["atraso_ms"]) == (situacao, falta_ms)
