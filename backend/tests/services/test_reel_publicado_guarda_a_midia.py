"""RN-87: publicar pela API leva o id da mídia e o short até o banco."""

import pytest
from app.domain.publicacao.publicacao import (
    MetadadosBase,
    MetadadosPublicacao,
    ModoPublicacao,
    Plataforma,
)
from app.services import instagram_api
from app.services.publicacao_destinos import ContextoPublicacao, PacotePublicacao


@pytest.mark.asyncio
async def test_o_destino_anota_a_midia_do_short(tmp_path, monkeypatch):
    anotados = []

    async def anotar(resultado, conta_id, short_id):
        anotados.append((resultado["video_id"], conta_id, short_id))

    monkeypatch.setattr(instagram_api, "anotar_reel_publicado", anotar)
    monkeypatch.setattr(
        instagram_api,
        "publicar_reel",
        lambda *_: {"video_id": "m1", "conta_id": "1784", "url": "u", "capa_aplicada": True},
    )
    plataforma = Plataforma.INSTAGRAM_REELS
    pacote = PacotePublicacao(
        plataforma=plataforma,
        modo=ModoPublicacao.API,
        arquivo=tmp_path / "s.mp4",
        metadados=MetadadosPublicacao(
            plataforma=plataforma, titulo="t", descricao="d", hashtags=[]
        ),
        alvo_id="short-1",
    )

    resultado = await instagram_api.DestinoInstagramReelsApi().publicar(pacote)

    assert anotados == [("m1", "1784", "short-1")]
    assert "conta_id" not in resultado  # não sobe para a resposta HTTP


@pytest.mark.asyncio
async def test_o_pacote_preparado_sabe_de_que_short_e(tmp_path):
    base = MetadadosBase("t")
    contexto = ContextoPublicacao(
        short_id="short-1", arquivo=tmp_path / "s.mp4", duracao_seg=30, vertical=True, base=base
    )
    pacote = await instagram_api.DestinoInstagramReelsApi().preparar(contexto)
    assert pacote.alvo_id == "short-1"
