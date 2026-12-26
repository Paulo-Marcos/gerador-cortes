"""RN-67: o que faltou guardar no envio único do #694.

O corte cujo envio não tem desfecho pode já estar no canal: riscar ou juntar o trataria como
se nunca tivesse saído, e apagaria o vídeo final antes de o operador conferir.
"""

from __future__ import annotations

import asyncio
import threading
from datetime import datetime

import httpx
import pytest
from app.domain.compartilhado.erros import PedidoInvalido
from app.domain.publicacao.envio import EnvioIncerto
from app.domain.publicacao.publicacao import ModoPublicacao, Plataforma
from app.domain.publicacao.ritmo_publicacao import EstadoItem
from app.infrastructure import instagram_graph
from app.models import Corte
from app.services import envio_unico, publicacao_lote, riscar_corte
from app.services.corte import CorteService
from app.services.liberacao_publicacao import liberar_publicacao
from googleapiclient.errors import HttpError

from tests.services.test_capa_atual_no_youtube import NOVA, Ambiente, ambiente  # noqa: F401
from tests.services.test_envio_unico import (  # noqa: F401
    SHORTS,
    _recusa,
    _short_avulso,
    limpo,
)


async def _marcar(ambiente: Ambiente, corte_id: str) -> None:  # noqa: F811
    async with ambiente.fabrica() as db, db.begin():
        (await db.get(Corte, corte_id)).youtube_envio_iniciado_em = datetime(2026, 1, 1)


async def _segundo_corte(ambiente: Ambiente) -> None:  # noqa: F811
    async with ambiente.fabrica() as db, db.begin():
        db.add(
            Corte(
                id="c2",
                projeto_id="p1",
                numero=2,
                inicio_seg=600.0,
                fim_seg=900.0,
                titulo_proposto="O vizinho",
            )
        )


@pytest.mark.asyncio
async def test_o_corte_interrompido_nao_se_risca_ate_o_operador_liberar(
    ambiente: Ambiente,  # noqa: F811
) -> None:
    await _marcar(ambiente, "c1")

    with pytest.raises(PedidoInvalido, match="envio.*YouTube.*Liberar publicação"):
        await riscar_corte.riscar("c1")
    assert ambiente.do_pacote.with_name("video.mp4").exists()

    await liberar_publicacao("c1", "youtube")
    assert (await riscar_corte.riscar("c1")).corte_id == "c1"


@pytest.mark.asyncio
@pytest.mark.parametrize("parado", ["c1", "c2"])
async def test_o_corte_interrompido_nao_se_junta_ate_o_operador_liberar(
    ambiente: Ambiente,  # noqa: F811
    parado: str,
) -> None:
    await _segundo_corte(ambiente)
    await _marcar(ambiente, parado)

    with pytest.raises(ValueError, match=f"#{parado[1]}.*envio.*YouTube.*Liberar publicação"):
        await CorteService.juntar_cortes("c1", "c2")

    await liberar_publicacao(parado, "youtube")
    await CorteService.juntar_cortes("c1", "c2")
    async with ambiente.fabrica() as db:
        assert (await db.get(Corte, "c1")).fim_seg == 900.0


def test_o_408_do_instagram_ao_publicar_e_duvida(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(httpx.Client, "post", lambda *_a, **_k: httpx.Response(408))

    with pytest.raises(EnvioIncerto, match="Instagram"):
        instagram_graph.publicar("t", "c", "k")


@pytest.mark.asyncio
async def test_publicar_numa_rede_nao_recusa_o_mesmo_video_na_outra(
    ambiente: Ambiente,  # noqa: F811
) -> None:
    await ambiente.capa("nova.png", NOVA)
    senha = envio_unico.pedido()
    await _short_avulso(ambiente)

    async def _subir() -> dict:
        return {"url": "https://i/m1"}

    reels = Plataforma.INSTAGRAM_REELS
    enviado = await envio_unico.do_item(
        "r1", "short", "s1", reels, ModoPublicacao.API, _subir, senha
    )
    assert enviado == {"url": "https://i/m1"}


@pytest.mark.asyncio
async def test_republicar_segue_quando_o_envio_que_subia_foi_recusado(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O short já tinha saído antes; o que subia não chegou ao ar, e o lote o republica."""
    await ambiente.capa("nova.png", NOVA)
    await _short_avulso(ambiente)
    pronto = ambiente.canal.next_chunk
    comecou, solta = threading.Event(), threading.Event()

    def _recusar_no_fim(**_k):
        comecou.set()
        assert solta.wait(10)
        raise _recusa(403)

    monkeypatch.setattr(ambiente.canal, "next_chunk", _recusar_no_fim)
    repetido = asyncio.create_task(_short_avulso(ambiente))
    assert await asyncio.to_thread(comecou.wait, 10)

    raias: list = []
    monkeypatch.setattr(publicacao_lote, "fire_and_forget", lambda c, name="": raias.append(c))
    lote = await publicacao_lote.criar(
        alvos=[("short", "s1")],
        plataformas=[SHORTS],
        opcoes=publicacao_lote.OpcoesDoLote(republicar=True),
    )
    solta.set()
    with pytest.raises(HttpError):
        await repetido
    monkeypatch.setattr(ambiente.canal, "next_chunk", pronto)
    for raia in raias:
        await raia

    assert lote.itens[0].estado is EstadoItem.PUBLICADO
