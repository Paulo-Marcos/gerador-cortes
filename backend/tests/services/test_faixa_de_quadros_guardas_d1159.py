"""D-1159: as guardas da filmstrip, achadas na pr-audit do PR #505.

- Nada do pedido vira caminho: só a versão da janela atual é servida, e a travessia
  de pasta não alcança um arquivo que existe de verdade fora de `proxies/` (o teste
  anterior passava sem a guarda, porque o alvo não existia);
- o ffmpeg que falha vira `ServicoExternoFalhou`, com o motivo, e não um 500;
- a faixa antiga presa no Windows não derruba a nova.
"""

import asyncio
from pathlib import Path

import pytest
import pytest_asyncio
from app.domain.compartilhado.erros import NaoEncontrado, ServicoExternoFalhou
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
async def test_versao_que_nao_e_a_atual_nao_serve_outro_arquivo(banco, extracoes):
    # Achado da auditoria: só a versão da janela atual vira caminho. Um sprite que
    # estiver no disco com outro nome não é servido por pedir o nome dele.
    _, pasta = banco
    atual = await servico.obter_faixa_de_quadros("c1")
    (pasta / "p1" / "proxies" / "quadros_c1_ffffffffff.jpg").write_bytes(b"outra")

    with pytest.raises(NaoEncontrado):
        await servico.caminho_da_imagem("c1", "ffffffffff")
    sprite = await servico.caminho_da_imagem("c1", atual["versao"])
    assert sprite.read_bytes() == b"jpeg"


@pytest.mark.asyncio
async def test_travessia_de_pasta_nao_alcanca_arquivo_fora_dos_proxies(banco, extracoes):
    # O alvo existe de verdade: sem a guarda, `quadros_c1_x/../../../segredo.jpg`
    # sairia de `proxies/` e acharia o arquivo (a pasta intermediária existe para o
    # `..` resolver também no Linux do CI).
    _, pasta = banco
    await servico.obter_faixa_de_quadros("c1")
    (pasta / "p1" / "proxies" / "quadros_c1_x").mkdir()
    (pasta / "segredo.jpg").write_bytes(b"segredo")

    with pytest.raises(NaoEncontrado):
        await servico.caminho_da_imagem("c1", "x/../../../segredo")


@pytest.mark.asyncio
async def test_ffmpeg_que_falha_vira_servico_externo(banco, monkeypatch):
    # Live truncada ou ilegível: a tela recebe o motivo (502), não um 500 genérico.
    async def falhar(*_args, **_kwargs):
        raise RuntimeError("O ffmpeg não montou a faixa de quadros: moov atom not found")

    monkeypatch.setattr(servico, "extrair_faixa_de_quadros", falhar)

    with pytest.raises(ServicoExternoFalhou, match="moov atom"):
        await servico.obter_faixa_de_quadros("c1")


@pytest.mark.asyncio
async def test_faixa_antiga_presa_no_windows_nao_derruba_a_nova(banco, extracoes, monkeypatch):
    # No Windows o arquivo aberto por outro processo recusa o `unlink`; a faixa nova
    # já está pronta, e apagar a antiga é só faxina.
    f, _ = banco
    await servico.obter_faixa_de_quadros("c1")
    async with f() as db:
        (await db.get(Corte, "c1")).fim_seg = 250
        await db.commit()
    apagar = Path.unlink

    def unlink_preso(self, missing_ok=False):
        if self.name.startswith("quadros_c1_"):
            raise PermissionError("o arquivo está em uso por outro processo")
        return apagar(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", unlink_preso)

    nova = await servico.obter_faixa_de_quadros("c1")

    assert nova["duracao_seg"] == 165.0
