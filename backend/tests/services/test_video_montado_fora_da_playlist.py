"""RN-69: o vídeo montado é de várias lives, e não entra na playlist de uma só."""

# O parâmetro que pede a fixture tem o nome dela.
# ruff: noqa: F811

from __future__ import annotations

import pytest
from app.models import Corte, Projeto
from app.services import youtube

from tests.services.test_capa_atual_no_youtube import NOVA, Ambiente, ambiente  # noqa: F401


@pytest.mark.asyncio
async def test_sobe_sem_procurar_nem_criar_a_playlist(
    ambiente: Ambiente, monkeypatch: pytest.MonkeyPatch
) -> None:
    await ambiente.capa("nova.png", NOVA)
    async with ambiente.fabrica() as db, db.begin():
        corte = await db.get_one(Corte, "c1")
        (await db.get_one(Projeto, corte.projeto_id)).montagem = "{}"
    procuradas: list[str] = []
    monkeypatch.setattr(
        youtube.YouTubeService,
        "_obter_ou_criar_playlist",
        staticmethod(lambda _youtube, titulo: procuradas.append(titulo)),
    )

    resultado = await youtube.YouTubeService.upload_video("c1")

    assert resultado["video_id"] == "vid1"
    assert procuradas == []
