"""D-1159: a filmstrip do editor, do banco ao sprite em cache.

O que se fixa aqui:
- a faixa cobre a MESMA janela da onda (o corte com o respiro): senão o quadro
  aparece deslocado do som, o defeito que a onda já pagou para não ter (D-451);
- a extração é preguiçosa e única: o primeiro pedido extrai, os outros leem o
  cache, e dois pedidos ao mesmo tempo rodam um ffmpeg só;
- a borda do corte mudou, a faixa muda junto, e a antiga sai do disco.
"""

import asyncio

import pytest
import pytest_asyncio
from app.domain.compartilhado.erros import NaoEncontrado
from app.models import Base, Corte, Projeto
from app.services import faixa_de_quadros as servico
from app.services.media_proxy import MediaProxyService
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
    f = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(servico, "AsyncSessionLocal", f)
    monkeypatch.setattr(servico, "projetos_dir", lambda: tmp_path)
    monkeypatch.setattr(MediaProxyService, "contexto_seg", staticmethod(lambda: (10, 5)))
    monkeypatch.setattr(
        MediaProxyService, "_resolver_video_path", staticmethod(lambda _p: "C:/lives/p1/video.mkv")
    )
    async with f() as db:
        db.add(
            Projeto(
                id="p1",
                youtube_url="u",
                transcricao_raw="[]",
                arquivo_video_path="video.mkv",
                duracao_segundos=3600,
            )
        )
        db.add(
            Corte(
                id="c1", projeto_id="p1", numero=1, status="proposto", inicio_seg=100, fim_seg=190
            )
        )
        await db.commit()
    yield f, tmp_path


@pytest.fixture
def extracoes(monkeypatch):
    pedidos = []

    async def extrair_falso(
        video, inicio_seg, duracao_seg, *, quantidade, largura, altura, destino
    ):
        pedidos.append((video, inicio_seg, duracao_seg, quantidade))
        await asyncio.sleep(0.01)
        destino.write_bytes(b"jpeg")

    monkeypatch.setattr(servico, "extrair_faixa_de_quadros", extrair_falso)
    return pedidos


@pytest.mark.asyncio
async def test_a_faixa_cobre_a_janela_da_onda(banco, extracoes):
    faixa = await servico.obter_faixa_de_quadros("c1")

    # 100 − 10 de respiro antes, 190 + 5 depois: a mesma conta da onda.
    assert extracoes == [("C:/lives/p1/video.mkv", 90.0, 105.0, 52)]
    assert faixa["offset_sec"] == 90.0
    assert faixa["duracao_seg"] == 105.0
    assert faixa["quantidade"] == 52
    assert faixa["passo_seg"] == pytest.approx(105.0 / 52)
    assert (faixa["largura_quadro"], faixa["altura_quadro"]) == (160, 90)


@pytest.mark.asyncio
async def test_o_sprite_mora_nos_proxies_do_projeto(banco, extracoes):
    _, pasta = banco
    faixa = await servico.obter_faixa_de_quadros("c1")

    sprite = await servico.caminho_da_imagem("c1", faixa["versao"])

    assert sprite.parent == pasta / "p1" / "proxies"
    assert sprite.read_bytes() == b"jpeg"


@pytest.mark.asyncio
async def test_o_segundo_pedido_le_o_cache(banco, extracoes):
    primeira = await servico.obter_faixa_de_quadros("c1")
    segunda = await servico.obter_faixa_de_quadros("c1")

    assert len(extracoes) == 1
    assert primeira == segunda


@pytest.mark.asyncio
async def test_pedidos_ao_mesmo_tempo_rodam_um_ffmpeg_so(banco, extracoes):
    # O StrictMode do dev pede duas vezes; dois ffmpeg na mesma live só gastam.
    await asyncio.gather(*(servico.obter_faixa_de_quadros("c1") for _ in range(3)))

    assert len(extracoes) == 1


@pytest.mark.asyncio
async def test_borda_nova_faixa_nova_e_a_antiga_sai(banco, extracoes):
    f, pasta = banco
    antiga = await servico.obter_faixa_de_quadros("c1")
    async with f() as db:
        (await db.get(Corte, "c1")).fim_seg = 250
        await db.commit()

    nova = await servico.obter_faixa_de_quadros("c1")

    assert nova["versao"] != antiga["versao"]
    assert nova["duracao_seg"] == 165.0
    assert [p.name for p in (pasta / "p1" / "proxies").iterdir()] == [
        f"quadros_c1_{nova['versao']}.jpg"
    ]


@pytest.mark.asyncio
async def test_corte_inexistente_e_nao_encontrado(banco, extracoes):
    with pytest.raises(NaoEncontrado):
        await servico.obter_faixa_de_quadros("nao-existe")
    assert extracoes == []


@pytest.mark.asyncio
async def test_live_fora_do_disco_e_nao_encontrado(banco, extracoes, monkeypatch):
    def sem_video(_p):
        raise ValueError("Arquivo de vídeo não encontrado em: video.mkv")

    monkeypatch.setattr(MediaProxyService, "_resolver_video_path", staticmethod(sem_video))

    with pytest.raises(NaoEncontrado, match="vídeo"):
        await servico.obter_faixa_de_quadros("c1")


@pytest.mark.asyncio
@pytest.mark.parametrize("versao", ["../../etc", "abc", "ABCDEF0123", "0123456789a"])
async def test_versao_fora_do_formato_nao_vira_caminho(banco, versao):
    with pytest.raises(NaoEncontrado):
        await servico.caminho_da_imagem("c1", versao)


@pytest.mark.asyncio
async def test_imagem_que_nao_foi_extraida_e_nao_encontrada(banco):
    with pytest.raises(NaoEncontrado):
        await servico.caminho_da_imagem("c1", "0123456789")
