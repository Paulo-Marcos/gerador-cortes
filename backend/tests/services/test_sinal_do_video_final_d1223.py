"""D-1223: `is_pos_producao` quer dizer "tem vídeo final agora", não "já teve render".

De ponta a ponta: o fim do render liga o sinal (`sincronizar_pos_producao`, a
porta real que finaliza), o gesto apaga o `upload_ready/video.mp4`, e o corte é
relido numa sessão NOVA e serializado como a API o entrega. Reler importa: o
riscar limpa um objeto já fora da sessão, e um zero só na memória não gravaria.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest
import pytest_asyncio
from app import database
from app.core import channel_paths
from app.models import Base, Corte, Projeto, StatusCorte
from app.routers.cortes_helpers import _corte_to_dict
from app.services import media_retention, riscar_corte
from app.services.corte import CorteService
from app.services.media_retention import MediaRetentionService
from app.services.projeto import ProjetoService
from app.services.render import finalizacao_do_corte
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

_MB = 1024 * 1024


def _desviar(monkeypatch, nome: str, original, novo) -> None:
    """Troca `nome` em todo módulo que o importou: cada um guarda o seu."""
    for modulo in list(sys.modules.values()):
        if getattr(modulo, nome, None) is original:
            monkeypatch.setattr(modulo, nome, novo)


@pytest.fixture
def raiz(monkeypatch, tmp_path) -> Path:
    _desviar(monkeypatch, "projetos_dir", channel_paths.projetos_dir, lambda: tmp_path)
    return tmp_path


@pytest_asyncio.fixture
async def fabrica(monkeypatch):
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    f = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    _desviar(monkeypatch, "AsyncSessionLocal", database.AsyncSessionLocal, f)
    async with f() as db:
        db.add(Projeto(id="p1", youtube_url="u"))
        await db.commit()
    yield f
    await engine.dispose()


@pytest.fixture(autouse=True)
def sem_gerar_bruto_nem_transcricao(monkeypatch):
    """O que roda ffmpeg ou lê a transcrição da live fica fora desta prova."""

    async def _nada(*_args, **_kwargs):
        return None

    monkeypatch.setattr(riscar_corte.bruto_do_corte, "iniciar_geracao", _nada)
    monkeypatch.setattr(CorteService, "sincronizar_transcricao_corte", _nada)


def _video_final(raiz: Path, corte_id: str) -> Path:
    return raiz / "p1" / "cortes" / corte_id / "upload_ready" / "video.mp4"


async def _renderizado(fabrica, raiz, corte_id: str = "c1", inicio: float = 0.0, **campos):
    """Um corte que passou pelo render final: vídeo no disco e o sinal ligado."""
    async with fabrica() as db:
        db.add(
            Corte(
                id=corte_id,
                projeto_id="p1",
                numero=int(inicio // 60) + 1,
                inicio_seg=inicio,
                fim_seg=inicio + 60.0,
                inicio_hms="00:00:00",
                fim_hms="00:01:00",
                status=StatusCorte.APROVADO,
                arquivo_clip_path=f"cortes/{corte_id}/clip_raw.mkv",
                **campos,
            )
        )
        await db.commit()
    video = _video_final(raiz, corte_id)
    for caminho in (
        video,
        video.parents[1] / "clip_raw.mkv",
        video.parents[1] / "clip_filtered.mp4",
    ):
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_bytes(b"x" * (_MB + 1))

    await finalizacao_do_corte.sincronizar_pos_producao(corte_id)

    assert (await _na_api(fabrica, corte_id))["is_pos_producao"] == 1
    return video


async def _na_api(fabrica, corte_id: str) -> dict:
    async with fabrica() as db:
        return _corte_to_dict(await db.get(Corte, corte_id))


async def _no_banco(fabrica, corte_id: str) -> int:
    async with fabrica() as db:
        return (await db.get(Corte, corte_id)).is_pos_producao


async def _limpar(fabrica) -> None:
    async with fabrica() as db:
        await ProjetoService.limpar_arquivos_projeto("p1", db)


@pytest.mark.asyncio
async def test_limpar_desliga_o_sinal_do_corte_que_perdeu_o_video_final(fabrica, raiz):
    video = await _renderizado(fabrica, raiz)

    await _limpar(fabrica)

    assert not video.exists()
    assert await _no_banco(fabrica, "c1") == 0
    assert (await _na_api(fabrica, "c1"))["is_pos_producao"] == 0


@pytest.mark.asyncio
async def test_riscar_e_trazer_de_volta_volta_sem_o_sinal(fabrica, raiz):
    video = await _renderizado(fabrica, raiz)

    await riscar_corte.riscar("c1")
    await riscar_corte.trazer_de_volta("c1")

    assert not video.exists()
    assert await _no_banco(fabrica, "c1") == 0
    d = await _na_api(fabrica, "c1")
    assert (d["status"], d["is_pos_producao"]) == (StatusCorte.APROVADO, 0)


@pytest.mark.asyncio
async def test_riscar_corte_ja_sem_bruto_tambem_desliga_o_sinal(fabrica, raiz):
    """O riscar só grava a segunda transação quando algo saiu; o vídeo final conta."""
    video = await _renderizado(fabrica, raiz)
    (video.parents[1] / "clip_raw.mkv").unlink(missing_ok=True)
    async with fabrica() as db:
        (await db.get(Corte, "c1")).arquivo_clip_path = ""
        await db.commit()

    await riscar_corte.riscar("c1")

    assert await _no_banco(fabrica, "c1") == 0


@pytest.mark.asyncio
async def test_limpar_conserva_o_sinal_do_fire_que_guarda_o_video_final(fabrica, raiz):
    """RN-15: o Fire com shorts pendentes guarda o mp4, então o vídeo final existe."""
    video = await _renderizado(fabrica, raiz, is_fire=True)
    (video.parents[1] / "clip_raw.mkv").write_bytes(b"x" * _MB)

    await _limpar(fabrica)

    assert video.exists()
    assert await _no_banco(fabrica, "c1") == 1


@pytest.mark.asyncio
async def test_video_final_em_uso_continua_ligado(fabrica, raiz, monkeypatch):
    """Windows segura o arquivo aberto: se ele não saiu, o corte ainda o tem."""
    video = await _renderizado(fabrica, raiz)
    apagar = Path.unlink

    def _em_uso(caminho, *args, **kwargs):
        if caminho == video:
            raise PermissionError("em uso")
        return apagar(caminho, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", _em_uso)

    await _limpar(fabrica)

    assert video.exists()
    assert await _no_banco(fabrica, "c1") == 1


@pytest.mark.parametrize(("no_tiktok", "sinal"), [(True, 0), (False, 1)])
@pytest.mark.asyncio
async def test_retencao_apos_upload_desliga_so_quando_o_video_final_sai(
    fabrica, raiz, no_tiktok, sinal
):
    video = await _renderizado(
        fabrica,
        raiz,
        youtube_video_id="abc",
        tiktok_publicado_em=datetime.now(UTC) if no_tiktok else None,
    )
    graded = video.parents[1] / "graded" / "clip_graded.mp4"
    graded.parent.mkdir(parents=True, exist_ok=True)
    graded.write_bytes(b"x" * (media_retention.MIN_VIDEO_BYTES + 1))

    # Como o upload do YouTube faz: o corte da sessão, depois o commit.
    async with fabrica() as db:
        MediaRetentionService.aplicar_apos_upload(await db.get(Corte, "c1"))
        await db.commit()

    assert video.exists() is bool(sinal)
    assert await _no_banco(fabrica, "c1") == sinal


@pytest.mark.asyncio
async def test_juntar_desliga_o_sinal_do_corte_que_sobrevive(fabrica, raiz):
    primeiro = await _renderizado(fabrica, raiz, "c1", inicio=0.0)
    await _renderizado(fabrica, raiz, "c2", inicio=60.0)

    await CorteService.juntar_cortes("c1", "c2")

    assert not primeiro.exists()
    assert await _no_banco(fabrica, "c1") == 0
    assert await _no_banco(fabrica, "c2") == 0
