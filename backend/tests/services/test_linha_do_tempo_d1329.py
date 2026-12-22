"""Linha do tempo da esteira: cada estação deixa hora de entrada e saída (D-1329)."""

from __future__ import annotations

import asyncio

import pytest
import pytest_asyncio
from app.models import Base, Corte, MarcoDaEsteira, Projeto, PublicacaoShort
from app.services import corte as corte_module
from app.services import linha_do_tempo
from app.services.corte import CorteService
from app.services.render import remotion_render
from app.services.render.render_progress import RenderProgressStore
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool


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
    for modulo in (linha_do_tempo, corte_module):
        monkeypatch.setattr(modulo, "AsyncSessionLocal", f)
    yield f
    await engine.dispose()


async def _marcos(fabrica, entidade_id: str) -> list[tuple[str, str, str]]:
    async with fabrica() as db:
        linhas = await db.scalars(
            select(MarcoDaEsteira)
            .where(MarcoDaEsteira.entidade_id == entidade_id)
            .order_by(MarcoDaEsteira.em, MarcoDaEsteira.marco)
        )
        return [(m.entidade, m.anterior, m.marco) for m in linhas]


async def _mudar(fabrica, modelo, ident: str, **campos) -> None:
    async with fabrica() as db, db.begin():
        obj = await db.get(modelo, ident)
        for campo, valor in campos.items():
            setattr(obj, campo, valor)


@pytest.mark.asyncio
async def test_cada_estacao_do_projeto_deixa_um_marco_com_o_status_anterior(fabrica):
    async with fabrica() as db, db.begin():
        db.add(Projeto(id="p1", youtube_url="u"))

    await _mudar(fabrica, Projeto, "p1", status="baixando")
    await _mudar(fabrica, Projeto, "p1", status="transcrevendo")

    marcos = await _marcos(fabrica, "p1")
    assert [(a, m) for _, a, m in marcos] == [
        ("", "pendente"),
        ("pendente", "baixando"),
        ("baixando", "transcrevendo"),
    ]
    assert {e for e, _, _ in marcos} == {"projeto"}


@pytest.mark.asyncio
async def test_mudar_outro_campo_nao_cria_marco(fabrica):
    async with fabrica() as db, db.begin():
        db.add(Projeto(id="p1", youtube_url="u"))

    await _mudar(fabrica, Projeto, "p1", titulo_live="outro título")
    await _mudar(fabrica, Projeto, "p1", status="pendente")

    assert len(await _marcos(fabrica, "p1")) == 1


@pytest.mark.asyncio
async def test_aprovar_pelo_operador_fica_na_linha_do_tempo(fabrica):
    async with fabrica() as db, db.begin():
        db.add(Projeto(id="p1", youtube_url="u"))
        db.add(Corte(id="c1", projeto_id="p1", numero=1, inicio_seg=0.0, fim_seg=400.0))

    await CorteService.aprovar("c1")

    assert await _marcos(fabrica, "c1") == [
        ("corte", "", "proposto"),
        ("corte", "proposto", "aprovado"),
    ]


@pytest.mark.asyncio
async def test_publicacao_marca_cada_estado(fabrica):
    async with fabrica() as db, db.begin():
        db.add(PublicacaoShort(id="pub1", alvo_tipo="corte", alvo_id="c1", plataforma="tiktok"))

    await _mudar(fabrica, PublicacaoShort, "pub1", estado="erro")

    assert await _marcos(fabrica, "pub1") == [
        ("publicacao", "", "aguardando"),
        ("publicacao", "aguardando", "erro"),
    ]


@pytest.mark.asyncio
async def test_cronometro_marca_inicio_e_conclusao(fabrica):
    async with linha_do_tempo.cronometrando("corte", "c1", "render"):
        pass

    marcos = {m for _, _, m in await _marcos(fabrica, "c1")}
    assert marcos == {"render_iniciado", "render_concluido"}


@pytest.mark.asyncio
async def test_cronometro_marca_a_falha_e_deixa_o_erro_subir(fabrica):
    with pytest.raises(RuntimeError):
        async with linha_do_tempo.cronometrando("corte", "c1", "render"):
            raise RuntimeError("ffmpeg caiu")

    assert {m for _, _, m in await _marcos(fabrica, "c1")} == {"render_iniciado", "render_falhou"}


@pytest.mark.asyncio
async def test_cronometro_marca_o_cancelamento(fabrica):
    dentro = asyncio.Event()

    async def render_longo():
        async with linha_do_tempo.cronometrando("corte", "c1", "render"):
            dentro.set()
            await asyncio.sleep(60)

    tarefa = asyncio.create_task(render_longo())
    await dentro.wait()
    tarefa.cancel()
    with pytest.raises(asyncio.CancelledError):
        await tarefa

    assert {m for _, _, m in await _marcos(fabrica, "c1")} == {
        "render_iniciado",
        "render_cancelado",
    }


@pytest.mark.asyncio
async def test_parar_no_meio_da_gravacao_do_marco_ainda_para(monkeypatch):
    """O driver pode trocar o cancelamento por um erro comum; o "Parar" vale igual."""
    gravando = asyncio.Event()

    class _SessaoQueTraduzOCancelamento:
        async def __aenter__(self):
            gravando.set()
            try:
                await asyncio.sleep(60)
            except asyncio.CancelledError:
                raise OSError("conexão interrompida") from None

        async def __aexit__(self, *_):
            return False

    monkeypatch.setattr(linha_do_tempo, "AsyncSessionLocal", _SessaoQueTraduzOCancelamento)
    tarefa = asyncio.create_task(linha_do_tempo.registrar_marco("corte", "c1", "render_iniciado"))
    await gravando.wait()
    tarefa.cancel()

    with pytest.raises(asyncio.CancelledError):
        await tarefa


@pytest.mark.asyncio
async def test_falha_ao_gravar_o_marco_nao_derruba_o_trabalho(monkeypatch):
    def banco_fora():
        raise OSError("disco cheio")

    monkeypatch.setattr(linha_do_tempo, "AsyncSessionLocal", banco_fora)

    async with linha_do_tempo.cronometrando("corte", "c1", "render"):
        feito = True

    assert feito


@pytest.mark.asyncio
async def test_render_final_grava_inicio_e_fim(fabrica, monkeypatch):
    async def pipeline_falso(corte_id, **_kwargs):
        return None

    monkeypatch.setattr(remotion_render, "renderizar_pipeline_otimizado", pipeline_falso)
    RenderProgressStore._progress.pop("c1", None)
    try:
        await remotion_render.RemotionRenderService.iniciar_render_background("c1", filtro="b")
    finally:
        RenderProgressStore._progress.pop("c1", None)
        remotion_render.TrabalhoEmVoo.limpar()

    assert {m for _, _, m in await _marcos(fabrica, "c1")} == {
        "render_iniciado",
        "render_concluido",
    }


@pytest.mark.asyncio
async def test_render_parcial_nao_conta_como_render_final(fabrica, monkeypatch):
    """Um render que para no meio a pedido baixaria a duração média do render inteiro."""

    async def pipeline_falso(corte_id, **_kwargs):
        return None

    monkeypatch.setattr(remotion_render, "renderizar_pipeline_otimizado", pipeline_falso)
    RenderProgressStore._progress.pop("c1", None)
    try:
        await remotion_render.RemotionRenderService.iniciar_render_background(
            "c1", filtro="b", parar_em="overlays"
        )
    finally:
        RenderProgressStore._progress.pop("c1", None)
        remotion_render.TrabalhoEmVoo.limpar()

    assert {m for _, _, m in await _marcos(fabrica, "c1")} == {
        "render_parcial_iniciado",
        "render_parcial_concluido",
    }


@pytest.mark.asyncio
async def test_banco_sem_a_tabela_ainda_grava_a_mudanca_de_status():
    """Um canal que ainda não subiu depois da release não tem a tabela; o status vale igual."""
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    sem_a_linha = [t for t in Base.metadata.sorted_tables if t.name != "linha_do_tempo"]
    async with engine.begin() as conn:
        await conn.run_sync(lambda c: Base.metadata.create_all(c, tables=sem_a_linha))
    f = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    try:
        async with f() as db, db.begin():
            db.add(Projeto(id="p1", youtube_url="u"))
        await _mudar(f, Projeto, "p1", status="baixando")

        async with f() as db:
            assert (await db.get(Projeto, "p1")).status == "baixando"
    finally:
        await engine.dispose()
