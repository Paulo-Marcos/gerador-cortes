"""D-1247: o cartão da Biblioteca e o mapa julgam "publicado" pela mesma regra (RN-15).

O mapa do Editor e da Biblioteca diz "Pronto" pelo `youtube_url_publicado`
(`frontend/src/lib/statusDoCorte.ts`); a listagem contava só o
`youtube_video_id`. O corte com a URL e sem o id, depois que a limpeza apagou o
`video.mp4`, era "Pronto" no mapa e "Renderizar 1 corte" no cartão.
"""

from __future__ import annotations

import pytest
import pytest_asyncio
from app.domain.projeto.redes_do_projeto import esta_no_youtube
from app.models import Base, Corte, Projeto, StatusCorte
from app.services import listagem_de_projetos
from app.services.listagem_de_projetos import listar_projetos
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool


@pytest_asyncio.fixture
async def banco(monkeypatch, tmp_path):
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    fabrica = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(listagem_de_projetos, "AsyncSessionLocal", fabrica)
    # Pasta vazia: nenhum corte tem `upload_ready/video.mp4`, como depois da limpeza.
    monkeypatch.setattr(listagem_de_projetos, "projetos_dir", lambda: tmp_path)
    yield fabrica
    await engine.dispose()


def _corte(cid: str, *, video_id: str = "", url: str = "", status=StatusCorte.PROCESSADO):
    return Corte(
        id=cid,
        projeto_id="p1",
        numero=1,
        inicio_seg=0.0,
        fim_seg=60.0,
        status=status,
        youtube_video_id=video_id,
        youtube_url_publicado=url,
        youtube_scheduled_at="",
    )


async def _projeto_com(fabrica, *cortes) -> dict:
    async with fabrica() as db:
        db.add_all([Projeto(id="p1", youtube_url="u1"), *cortes])
        await db.commit()
    (projeto,) = await listar_projetos()
    return projeto


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [StatusCorte.APROVADO, StatusCorte.PROCESSADO])
async def test_corte_so_com_a_url_do_youtube_e_sem_mp4_conta_como_pronto(banco, status):
    projeto = await _projeto_com(banco, _corte("c1", url="https://youtu.be/abc", status=status))

    assert projeto["total_video_pronto"] == 1
    # A condição do "Renderizar N cortes" em `proximoPasso.ts`: pronto < aprovados.
    assert projeto["total_video_pronto"] >= projeto["total_aprovados"]


@pytest.mark.asyncio
async def test_corte_so_com_a_url_conta_como_publicado_no_cartao_e_na_rede(banco):
    """Sem isso o próximo passo pularia o render e pediria "Publicar" o corte no ar."""
    projeto = await _projeto_com(banco, _corte("c1", url="https://youtu.be/abc"))
    redes = {rede["plataforma"]: rede for rede in projeto["redes_do_horizontal"]}

    # `estaProntoPraYoutube` no front: publicados == cortes.
    assert projeto["total_publicados"] == projeto["total_cortes"] == 1
    assert redes["youtube"] == {"plataforma": "youtube", "publicados": 1, "completa": True}


@pytest.mark.asyncio
async def test_corte_proposto_so_com_a_url_conta_no_publicado_e_nao_no_pronto(banco):
    """As populações ficam como estavam: publicados é o não riscado; pronto, o entregue."""
    projeto = await _projeto_com(
        banco, _corte("c1", url="https://youtu.be/abc", status=StatusCorte.PROPOSTO)
    )

    assert (projeto["total_publicados"], projeto["total_video_pronto"]) == (1, 0)


@pytest.mark.asyncio
async def test_corte_riscado_so_com_a_url_fica_fora_do_publicado(banco):
    projeto = await _projeto_com(
        banco, _corte("c1", url="https://youtu.be/abc", status=StatusCorte.REJEITADO)
    )

    assert (projeto["total_cortes"], projeto["total_publicados"]) == (0, 0)


@pytest.mark.parametrize(
    ("video_id", "url", "esperado"),
    [
        ("abc", "https://youtu.be/abc", True),
        ("abc", "", True),
        ("", "https://youtu.be/abc", True),
        ("", "", False),
        (None, None, False),
    ],
)
def test_esta_no_youtube_aceita_o_id_ou_a_url(video_id, url, esperado):
    assert esta_no_youtube(video_id, url) is esperado
