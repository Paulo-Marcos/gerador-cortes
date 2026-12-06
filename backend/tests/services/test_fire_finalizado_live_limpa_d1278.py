"""D-1278: finalizar o Fire de uma live já limpa solta a mídia que ele guardava.

O Limpar da live poupa a mídia do Fire com shorts pendentes (RN-15) e marca a
live como limpa mesmo assim. Na PROD, em 06/12/2026, cinco lives "limpas" ainda
ocupavam 16,6 GB: os Fires tinham sido finalizados depois e nada soltou o bruto
e as camadas dos shorts. Reabrir o Fire, ao contrário, não pode apagar nada: é o
operador dizendo que ainda vai trabalhar nele.
"""

import pytest
import pytest_asyncio
from app.models import Base, Corte, Projeto
from app.services import media_retention as media_retention_module
from app.services import shorts as servico
from app.services.media_retention import MediaRetentionService, RetentionReport
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool


@pytest_asyncio.fixture
async def ambiente(monkeypatch, tmp_path):
    from app.core import channel_paths

    monkeypatch.setattr(channel_paths, "projetos_dir", lambda: tmp_path)
    monkeypatch.setattr(media_retention_module, "projetos_dir", lambda: tmp_path)

    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(servico, "AsyncSessionLocal", factory)

    yield factory, tmp_path
    await engine.dispose()


async def _semear_fire_pendente(factory, raiz, *, live_limpa: bool) -> dict:
    """O retrato da PROD: o bruto e a camada do short guardados pelo Fire pendente."""
    corte_dir = raiz / "p1" / "cortes" / "c1"
    short_dir = corte_dir / "shorts" / "s1"
    short_dir.mkdir(parents=True)
    arquivos = {
        "bruto": corte_dir / "clip_raw_1.mkv",
        "camada": short_dir / "camada_final.mov",
        "metadado": corte_dir / "metadata.json",
    }
    for caminho in arquivos.values():
        caminho.write_bytes(b"x" * 1024)

    async with factory() as db:
        db.add(Projeto(id="p1", youtube_url="u", titulo_live="t", arquivos_limpos=live_limpa))
        db.add(
            Corte(
                id="c1",
                projeto_id="p1",
                numero=1,
                is_fire=True,
                arquivo_clip_path="cortes/c1/clip_raw_1.mkv",
            )
        )
        await db.commit()
    return arquivos


async def _ler(factory) -> tuple[Projeto, Corte]:
    async with factory() as db:
        return await db.get(Projeto, "p1"), await db.get(Corte, "c1")


@pytest.mark.asyncio
async def test_finalizar_o_fire_de_live_limpa_solta_a_midia_guardada(ambiente):
    factory, raiz = ambiente
    arquivos = await _semear_fire_pendente(factory, raiz, live_limpa=True)

    await servico.marcar_finalizado("c1", True)

    projeto, corte = await _ler(factory)
    assert not arquivos["bruto"].exists()
    assert not arquivos["camada"].exists()
    # O que documenta o trabalho fica, como no Limpar.
    assert arquivos["metadado"].exists()
    assert corte.arquivo_clip_path == ""
    assert projeto.arquivos_limpos


@pytest.mark.asyncio
async def test_finalizar_em_live_ainda_nao_limpa_nao_apaga_nada(ambiente):
    """Quem decide limpar a live é o Limpar; finalizar o Fire só tira o adiamento."""
    factory, raiz = ambiente
    arquivos = await _semear_fire_pendente(factory, raiz, live_limpa=False)

    await servico.marcar_finalizado("c1", True)

    _, corte = await _ler(factory)
    assert all(caminho.exists() for caminho in arquivos.values())
    assert corte.arquivo_clip_path == "cortes/c1/clip_raw_1.mkv"


@pytest.mark.asyncio
async def test_reabrir_o_fire_de_live_limpa_nao_apaga_nada(ambiente):
    """Reabrir devolve o Fire à fila: ele volta a guardar a mídia (RN-15)."""
    factory, raiz = ambiente
    arquivos = await _semear_fire_pendente(factory, raiz, live_limpa=True)

    resposta = await servico.marcar_finalizado("c1", False)

    _, corte = await _ler(factory)
    assert resposta["finalizado_em"] is None
    assert all(caminho.exists() for caminho in arquivos.values())
    assert corte.arquivo_clip_path == "cortes/c1/clip_raw_1.mkv"


@pytest.mark.asyncio
async def test_reabrir_depois_de_soltar_mantem_a_live_limpa(ambiente):
    """A mídia já saiu: reabrir não tem o que devolver e a live segue limpa."""
    factory, raiz = ambiente
    await _semear_fire_pendente(factory, raiz, live_limpa=True)
    await servico.marcar_finalizado("c1", True)

    resposta = await servico.marcar_finalizado("c1", False)

    projeto, corte = await _ler(factory)
    assert resposta["finalizado_em"] is None
    assert corte.shorts_finalizados_em is None
    assert projeto.arquivos_limpos


@pytest.mark.asyncio
async def test_midia_que_nao_sai_devolve_a_live_para_limpar(ambiente, monkeypatch):
    """Arquivo em uso no Windows: a live volta a aparecer como não limpa."""
    factory, raiz = ambiente
    await _semear_fire_pendente(factory, raiz, live_limpa=True)
    em_uso = RetentionReport(pulados=["cortes/c1/clip_raw_1.mkv: midia pesada nao removida"])
    monkeypatch.setattr(MediaRetentionService, "limpar_corte", classmethod(lambda cls, c: em_uso))

    await servico.marcar_finalizado("c1", True)

    projeto, _ = await _ler(factory)
    assert not projeto.arquivos_limpos
