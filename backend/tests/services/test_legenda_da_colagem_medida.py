"""Na colagem, a legenda de cada pedaço entra onde a voz dele entra no arquivo.

Cada pedaço fecha em quadro inteiro e dura um pouco mais que o pedido. O render mede
os pedaços depois de recortá-los e só então monta a legenda.
"""

import json

import pytest
from app.domain.short import segmentos_short
from app.domain.short.transcricao_fiel import Palavra
from app.models import Short
from app.services.render import render_short
from app.services.transcricao_fiel import TranscricaoFiel

from tests.services.test_render_short_d466 import (  # noqa: F401 — fixtures
    ambiente,
    bundles,
    jobs,
    palco_sem_remotion,
)

_PEDACOS = [{"inicio_seg": 10.0, "fim_seg": 13.02}, {"inicio_seg": 55.0, "fim_seg": 60.0}]


async def _render(factory, raiz, monkeypatch, medida) -> list[dict]:
    from app.services import legendas_short

    async def _transcricao(_corte_id):
        return TranscricaoFiel([Palavra("um", 11.0, 11.3), Palavra("dois", 56.0, 56.3)], "x")

    medidos: list[str] = []

    async def _medir(caminho):
        medidos.append(caminho.name)
        return medida

    monkeypatch.setattr(legendas_short.transcricao_fiel, "obter_do_corte", _transcricao)
    monkeypatch.setattr(render_short, "probe_duracao", _medir)
    async with factory() as db:
        short = await db.get(Short, "s1")
        short.segmentos = segmentos_short.para_json(segmentos_short.de_json(_PEDACOS))
        await db.commit()

    await render_short.renderizar_short("s1")

    assert medidos == ["base_final_seg0.mp4", "base_final_seg1.mp4"]
    props = raiz / "p1/cortes/c1/shorts/s1/camada_final.props.json"
    return json.loads(props.read_text(encoding="utf-8"))["captions"]


@pytest.mark.asyncio
@pytest.mark.parametrize(("medida", "segunda_palavra_ms"), [(3.0333, 4033), (None, 4020)])
async def test_o_segundo_pedaco_entra_no_fim_medido_do_primeiro(
    ambiente,  # noqa: F811
    jobs,  # noqa: F811
    monkeypatch,
    medida,
    segunda_palavra_ms,
):
    factory, raiz = ambiente

    captions = await _render(factory, raiz, monkeypatch, medida)

    assert [c["startMs"] for c in captions] == [1000, segunda_palavra_ms]


@pytest.mark.asyncio
async def test_so_o_render_final_guarda_a_legenda_que_queimou(ambiente, jobs):  # noqa: F811
    """RN-56: a conferência lê daqui o que está no arquivo."""
    _, raiz = ambiente
    pasta = raiz / "p1/cortes/c1/shorts/s1"

    await render_short.renderizar_previa("s1")
    assert not list(pasta.glob("*.legenda.json"))

    await render_short.renderizar_short("s1")
    registro = json.loads((pasta / "short.mp4.legenda.json").read_text(encoding="utf-8"))
    assert (registro["captions"], registro["fonte"]) == ([], "auto_legenda")
