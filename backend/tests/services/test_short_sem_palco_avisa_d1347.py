"""D-1347: o gerador do palco falhou, e o short pronto diz que saiu sem ele."""

from __future__ import annotations

import json

import pytest
import pytest_asyncio
from app.models import Corte, Short
from app.routers.shorts_schemas import ProntosResponse, ShortsDoCorteResponse
from app.services import palco_short_png, shorts, shorts_prontos
from app.services.render import render_short

from tests.services.test_render_short_d466 import ambiente, bundles, jobs

__all__ = ["ambiente", "bundles", "jobs"]

pytestmark = pytest.mark.asyncio

REGIOES = {
    "crop_facecam": {"x": 24, "y": 410, "w": 340, "h": 260},
    "crop_tela": {"x": 365, "y": 180, "w": 1325, "h": 720},
}


class Bancada:
    """Um short com palco e um gerador que falha enquanto `codigo` não for zero."""

    def __init__(self, sessoes):
        self.sessoes = sessoes
        self.codigo = 1

    async def mudar_corte(self, **campos) -> None:
        await self._mudar(Corte, "c1", campos)

    async def mudar_short(self, **campos) -> None:
        await self._mudar(Short, "s1", campos)

    async def _mudar(self, modelo, alvo: str, campos: dict) -> None:
        async with self.sessoes() as db:
            linha = await db.get(modelo, alvo)
            for campo, valor in campos.items():
                setattr(linha, campo, valor)
            await db.commit()

    async def no_card(self) -> str | None:
        """O que a tela do corte recebe, depois do filtro do `response_model`."""
        resposta = ShortsDoCorteResponse(shorts=await shorts.listar_shorts("c1"))
        return resposta.shorts[0].saiu_sem_palco

    async def na_central(self) -> str | None:
        resposta = ProntosResponse(shorts=await shorts_prontos.listar_prontos())
        return resposta.shorts[0].saiu_sem_palco


@pytest_asyncio.fixture
async def bancada(ambiente, jobs, monkeypatch, tmp_path):  # noqa: F811
    sessoes, _ = ambiente
    for modulo in (shorts, shorts_prontos):
        monkeypatch.setattr(modulo, "AsyncSessionLocal", sessoes)
    monkeypatch.setattr(palco_short_png, "_cache_dir", lambda: tmp_path / "palcos")
    monkeypatch.setattr(palco_short_png, "_componentes_do_canal", dict)
    aqui = Bancada(sessoes)

    async def gerador(destino, _props_path):
        if aqui.codigo == 0:
            destino.write_bytes(b"png")
        return aqui.codigo, "Error: bundle exploded"

    monkeypatch.setattr(palco_short_png, "_rodar_node", gerador)
    await aqui.mudar_corte(layout_youtube=json.dumps(REGIOES))
    return aqui


async def test_o_video_sem_palco_por_falha_fica_pronto_e_avisa(bancada):
    pronto = await render_short.renderizar_short("s1")

    assert pronto["arquivo_short_path"], "a falha do palco não derruba o render"
    assert await bancada.no_card() == "video"
    # A central só lista o que tem arquivo no disco, e aqui o ffmpeg é dublê.
    arquivo = render_short.diretorio_do_short("p1", "c1", "s1") / "short.mp4"
    arquivo.write_bytes(b"video")
    assert await bancada.na_central() == "video"


async def test_renderizar_de_novo_com_o_gerador_de_pe_tira_o_aviso(bancada):
    await render_short.renderizar_short("s1")
    bancada.codigo = 0

    await render_short.renderizar_short("s1")

    assert await bancada.no_card() is None


async def test_moldura_desligada_de_proposito_nao_avisa(bancada):
    await bancada.mudar_short(moldura="nenhuma")

    await render_short.renderizar_short("s1")

    assert await bancada.no_card() is None


async def test_corte_sem_regiao_nao_avisa(bancada):
    """Sem região o short é o recorte do quadro cru: renderizar de novo não traria o palco."""
    await bancada.mudar_corte(layout_youtube="{}")

    await render_short.renderizar_short("s1")

    assert await bancada.no_card() is None


async def test_a_previa_avisa_por_ela_e_o_video_por_ele(bancada):
    await render_short.renderizar_previa("s1")
    assert await bancada.no_card() == "previa"

    bancada.codigo = 0
    await render_short.renderizar_short("s1")
    assert await bancada.no_card() is None, "o vídeo tem o palco; a prévia saiu de cena"
