"""A capa do TikTok tirada de um quadro avisa quando o quadro saiu do vídeo (RN-76).

Banco, serviço da capa e registro do vídeo final são os de verdade; só o FFmpeg, o
rasterizador e a identidade do canal são trocados. O vídeo mostra 1000 a 1100 s da live.
"""

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from app.models import Corte, MetadadoCorte
from app.routers import export as rota_do_status
from app.routers import metadados as rota_do_metadado
from app.services import capa_tiktok, estilo_da_capa
from app.services.render import origem_dos_artefatos
from sqlalchemy import select

from tests.services.test_layout_segue_o_trecho import bancada  # noqa: F401 — fixture

_INTEIRO = [(1000.0, 1100.0)]
_SEM_O_COMECO = [(1050.0, 1100.0)]
_SEM_OUTRO_PEDACO = [(1000.0, 1060.0), (1090.0, 1100.0)]


def _video_feito_de(projetos: Path, trechos, /, **registro) -> None:
    final = projetos / "p1" / "cortes" / "c1" / "upload_ready" / "video.mp4"
    final.parent.mkdir(parents=True, exist_ok=True)
    final.write_bytes(b"x" * 99)
    dados = {"identidade": "x", "bruto": "b", "trechos": trechos, **registro}
    (final.parent / "video.mp4.origem.json").write_text(json.dumps(dados))


@pytest_asyncio.fixture
async def corte(bancada, monkeypatch):  # noqa: F811
    projetos = bancada.projetos
    for modulo in (capa_tiktok, origem_dos_artefatos, rota_do_status):
        monkeypatch.setattr(modulo, "projetos_dir", lambda: projetos)
    monkeypatch.setattr(capa_tiktok, "AsyncSessionLocal", bancada.sessoes)
    monkeypatch.setattr(
        capa_tiktok, "identidade_do_canal_ativo", lambda: SimpleNamespace(handle="canal", nome="")
    )
    monkeypatch.setattr(estilo_da_capa, "ajuste_do_layout", lambda: {})
    monkeypatch.setattr(
        estilo_da_capa,
        "estilo_do_palco",
        lambda *_a, **_k: {"estilo": "limpo", "fundoLimpo": "aurora"},
    )
    monkeypatch.setattr(capa_tiktok, "probe_duracao", AsyncMock(return_value=100.0))

    async def quadro(cmd, **_k):
        Path(cmd[-1]).write_bytes(b"jpg")

    async def png(destino, _props):
        destino.write_bytes(b"png")

    monkeypatch.setattr(capa_tiktok, "run_ffmpeg_simple", quadro)
    monkeypatch.setattr(capa_tiktok, "_rasterizar", png)
    async with bancada.sessoes() as db:
        (await db.get(Corte, "c1")).status = "processado"
        db.add(MetadadoCorte(id="m1", corte_id="c1", texto_capa="SELIC"))
        await db.commit()
    _video_feito_de(projetos, _INTEIRO)
    return bancada


async def _avisa(bancada) -> bool:  # noqa: F811
    """O que o modal da capa e as telas de publicar recebem: têm de dizer o mesmo."""
    async with bancada.sessoes() as db:
        no_modal = (await rota_do_metadado.obter_metadado("c1", db))["capa_tiktok_fora_do_video"]
        (item,) = (await rota_do_status.status_export("p1", db))["cortes"]
    assert item["capa_tiktok_fora_do_video"] == no_modal
    return no_modal


async def _capa_de_quadro(instante: float | None = None) -> None:
    await capa_tiktok.gerar("c1", origem="frame", instante_seg=instante)


@pytest.mark.asyncio
async def test_avisa_quando_o_trecho_do_quadro_saiu_do_video(corte):
    await _capa_de_quadro()  # aos 33 s: 1033 s da live
    assert await _avisa(corte) is False
    _video_feito_de(corte.projetos, _SEM_O_COMECO)
    assert await _avisa(corte) is True


@pytest.mark.asyncio
async def test_a_troca_que_manteve_o_trecho_do_quadro_nao_avisa(corte):
    await _capa_de_quadro()
    _video_feito_de(corte.projetos, _SEM_OUTRO_PEDACO)
    assert await _avisa(corte) is False


@pytest.mark.asyncio
async def test_vale_o_ponto_da_live_e_nao_o_segundo_do_video(corte):
    """Aos 55 s do vídeo sem o meio toca 1095 s da live, e não 1055 s."""
    _video_feito_de(corte.projetos, [(1000.0, 1050.0), (1090.0, 1100.0)])
    await _capa_de_quadro(55.0)
    _video_feito_de(corte.projetos, [(1000.0, 1080.0)])
    assert await _avisa(corte) is True


async def _refazer_com_arte():
    await capa_tiktok.salvar_arte("c1", b"png", "arte.png")
    await capa_tiktok.gerar("c1")


async def _subir_pronta():
    await capa_tiktok.salvar_upload("c1", b"png", "capa.png")


@pytest.mark.asyncio
@pytest.mark.parametrize("trocar", [_capa_de_quadro, _refazer_com_arte, _subir_pronta])
async def test_trocar_a_capa_tira_o_aviso(corte, trocar):
    await _capa_de_quadro()
    _video_feito_de(corte.projetos, _SEM_O_COMECO)
    assert await _avisa(corte) is True
    await trocar()
    assert await _avisa(corte) is False


@pytest.mark.asyncio
@pytest.mark.parametrize("registro", [{"trechos": None}, {"identidade": "em troca"}])
async def test_sem_saber_o_que_o_video_mostra_nao_acusa(corte, registro):
    await _capa_de_quadro()
    _video_feito_de(corte.projetos, _SEM_O_COMECO, **registro)
    assert await _avisa(corte) is False


@pytest.mark.asyncio
async def test_quadro_de_video_sem_registro_nunca_acusa(corte):
    _video_feito_de(corte.projetos, None)
    await _capa_de_quadro()
    _video_feito_de(corte.projetos, _SEM_O_COMECO)
    assert await _avisa(corte) is False


@pytest.mark.asyncio
async def test_video_trocado_enquanto_o_quadro_sai_fica_sem_saber(corte, monkeypatch):
    """O quadro pode ser do vídeo antigo ou do novo: situar por um dos dois seria palpite."""

    async def quadro_no_meio_da_troca(cmd, **_k):
        Path(cmd[-1]).write_bytes(b"jpg")
        _video_feito_de(corte.projetos, _SEM_O_COMECO)

    monkeypatch.setattr(capa_tiktok, "run_ffmpeg_simple", quadro_no_meio_da_troca)
    await _capa_de_quadro()
    async with corte.sessoes() as db:
        meta = (await db.scalars(select(MetadadoCorte))).one()
    assert meta.thumbnail_tiktok_path and meta.capa_tiktok_na_live is None
