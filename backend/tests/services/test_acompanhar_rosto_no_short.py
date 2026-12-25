"""Acompanhar o rosto (RN-62) do short gravado ao plano que a prévia e o render leem.

O detector é trocado por uma leitura conhecida; quem prova o caminho com vídeo e
detector de verdade é `tests/infrastructure/test_acompanhar_rosto_na_live.py`.
"""

import json
import sqlite3
from types import SimpleNamespace

import pytest
import pytest_asyncio
from app.domain.short.enquadramento_rosto import RostoDetectado
from app.domain.short.shorts import ResultadoSugestoes, SugestaoShort
from app.infrastructure.detector_rosto import DeteccaoIndisponivel
from app.infrastructure.rosto_na_regiao import LeituraDaRegiao
from app.models import Base, Corte, LayoutPreset, Projeto, Short
from app.services import palco_shorts, rosto_no_palco
from app.services import shorts as shorts_servico
from sqlalchemy import create_engine, insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from tests.test_schema_no_boot_d701 import _banco_antigo, _boot

CAMERA = {"x": 40, "y": 140, "w": 1840, "h": 814}
CENTRO_DE_HOJE = 681


@pytest_asyncio.fixture
async def fabrica(monkeypatch, tmp_path):
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    fabrica = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(palco_shorts, "AsyncSessionLocal", fabrica)
    monkeypatch.setattr(shorts_servico, "AsyncSessionLocal", fabrica)
    bruto = tmp_path / "bruto.mp4"
    bruto.write_bytes(b"video")
    monkeypatch.setattr(rosto_no_palco, "_achar_bruto", lambda corte: bruto)
    monkeypatch.setattr(rosto_no_palco, "_leituras", {})
    async with fabrica() as db:
        db.add(Projeto(id="p1", youtube_url="u"))
        db.add(
            Corte(
                id="c1",
                projeto_id="p1",
                numero=1,
                inicio_seg=0.0,
                fim_seg=100.0,
                inicio_hms="00:00:00.000",
                fim_hms="00:01:40.000",
                duracao_clip_seg=100.0,
                layout_youtube=json.dumps({"crop_facecam": CAMERA}),
            )
        )
        # Sem dizer nada sobre o rosto: é o short que já existia.
        db.add(
            Short(
                id="antigo",
                corte_id="c1",
                numero=1,
                inicio_seg=10.0,
                fim_seg=40.0,
                arranjo_palco="pessoa_em_janela",
            )
        )
        await db.commit()
    yield fabrica
    await engine.dispose()


@pytest.fixture
def leitor(monkeypatch):
    """O que o detector vê, e a lista do que lhe foi pedido."""
    visto = SimpleNamespace(centros=[0.3], pedidos=[], livre=(0.0, 1.0), falha=False)

    async def _ler(video, regiao, instantes):
        visto.pedidos.append((regiao, instantes))
        if visto.falha:
            raise DeteccaoIndisponivel("sem OpenCV")
        quadros = [
            [RostoDetectado(centro_x=c, largura=0.2) for c in visto.centros] for _ in instantes
        ]
        return LeituraDaRegiao(quadros, visto.livre)

    monkeypatch.setattr(rosto_no_palco, "ler_regiao", _ler)
    return visto


async def _novo() -> str:
    criado = await shorts_servico.criar_manual("c1", inicio_seg=10.0, fim_seg=40.0)
    await _mudar(criado["id"], arranjo_palco="pessoa_em_janela")
    return criado["id"]


async def _mudar(short_id: str, **campos) -> dict:
    return await shorts_servico.atualizar_short(
        short_id, shorts_servico.AtualizarShortDTO(**campos)
    )


async def _inicio(short_id: str) -> int:
    return (await palco_shorts.resolver_para_render(short_id))["plano"].recortes[0].desloca[0]


@pytest.mark.asyncio
async def test_o_short_novo_nasce_acompanhando_o_rosto(fabrica, leitor):
    manual = await shorts_servico.criar_manual("c1", inicio_seg=0.0, fim_seg=30.0)
    contexto = SimpleNamespace(corte_id="c1", projeto_id="p1")
    da_ia = await shorts_servico.registrar_sugestoes(
        contexto,
        ResultadoSugestoes(
            sugestoes=[
                SugestaoShort(
                    titulo="t", gancho="g", inicio_seg=50.0, fim_seg=80.0, score=9, justificativa=""
                )
            ],
            descartes=[],
        ),
    )

    assert manual["acompanhar_rosto"] is True
    assert [s["acompanhar_rosto"] for s in da_ia] == [True]


@pytest.mark.asyncio
async def test_a_janela_do_short_novo_vai_ao_rosto(fabrica, leitor):
    short_id = await _novo()

    assert await _inicio(short_id) == 192
    assert (await palco_shorts.plano_desenhavel(short_id))["rosto"]["estado"] == "no_rosto"


@pytest.mark.asyncio
async def test_o_short_que_ja_existia_continua_no_centro(fabrica, leitor):
    assert await _inicio("antigo") == CENTRO_DE_HOJE
    assert (await palco_shorts.plano_desenhavel("antigo"))["rosto"]["estado"] == "desligado"
    assert leitor.pedidos == [], "nem olha o vídeo de quem não pediu"


def test_o_boot_deixa_desligado_o_short_de_antes_da_coluna(tmp_path, monkeypatch):
    db = tmp_path / "antigo.db"
    _banco_antigo(db)
    engine = create_engine(f"sqlite:///{db.as_posix()}")
    with engine.begin() as conn:
        # O Core aplica os defaults do modelo: é a linha que o app teria gravado.
        conn.execute(insert(Short).values(id="s-antigo", corte_id="c1", numero=1))
        conn.exec_driver_sql("ALTER TABLE shorts DROP COLUMN acompanhar_rosto")
    engine.dispose()

    _boot(db, monkeypatch)

    with sqlite3.connect(db) as c:
        linhas = c.execute("SELECT acompanhar_rosto FROM shorts WHERE id = 's-antigo'").fetchall()
    assert linhas == [(0,)]


@pytest.mark.asyncio
async def test_o_operador_liga_e_desliga(fabrica, leitor):
    short_id = await _novo()

    assert (await _mudar(short_id, acompanhar_rosto=False))["acompanhar_rosto"] is False
    assert await _inicio(short_id) == CENTRO_DE_HOJE
    assert (await _mudar("antigo", acompanhar_rosto=True))["acompanhar_rosto"] is True
    assert await _inicio("antigo") == 192


@pytest.mark.asyncio
async def test_mexer_em_outra_coisa_nao_religa_o_que_foi_desligado(fabrica, leitor):
    short_id = await _novo()
    await _mudar(short_id, acompanhar_rosto=False)

    assert (await _mudar(short_id, inicio_seg=12.0))["acompanhar_rosto"] is False


@pytest.mark.asyncio
async def test_a_previa_desenha_o_mesmo_quadro_do_render(fabrica, leitor):
    short_id = await _novo()

    previa = await palco_shorts.plano_desenhavel(short_id)
    render = (await palco_shorts.resolver_para_render(short_id))["plano"]

    assert previa["recortes"] == [{"regiao": "pessoa", **render.recortes[0].desenho}]
    assert previa["recortes"][0]["destino"]["x"] == -render.recortes[0].corte_interno[2] == -192
    assert len(leitor.pedidos) == 1, "a segunda consulta usa a leitura da primeira"


@pytest.mark.asyncio
async def test_o_que_foi_ajustado_a_mao_nao_e_reescrito(fabrica, leitor):
    recorte = {"pessoa": {"x": 100, "y": 200, "w": 1500, "h": 700}}
    ajuste = {"pessoa": {"x": 90, "y": 400, "w": 900, "h": 900}}
    short_id = await _novo()
    await _mudar(short_id, recortes_palco=recorte, ajustes_palco=ajuste, foco_x=0.8)

    previa = await palco_shorts.plano_desenhavel(short_id)

    assert previa["rosto"]["estado"] == "no_rosto"
    assert previa["recortes"][0]["origem"] == recorte["pessoa"]
    assert previa["recortes"][0]["recorta"] == ajuste["pessoa"]
    assert leitor.pedidos[0][0] == recorte["pessoa"], "o rosto é procurado no recorte da mão"
    async with fabrica() as db:
        gravado = await db.get(Short, short_id)
    assert json.loads(gravado.recortes_palco) == recorte
    assert json.loads(gravado.ajustes_palco) == ajuste
    assert gravado.foco_x == 0.8


@pytest.mark.asyncio
async def test_mudar_as_bordas_procura_o_rosto_de_novo(fabrica, leitor):
    short_id = await _novo()
    await _inicio(short_id)
    leitor.centros = [0.7]
    await _mudar(short_id, inicio_seg=60.0, fim_seg=90.0)

    assert await _inicio(short_id) > CENTRO_DE_HOJE
    assert all(60.0 < t < 90.0 for t in leitor.pedidos[-1][1])


@pytest.mark.asyncio
async def test_o_short_colado_so_olha_o_que_toca(fabrica, leitor):
    short_id = await _novo()
    await _mudar(
        short_id,
        segmentos=[
            {"inicio_seg": 10.0, "fim_seg": 20.0},
            {"inicio_seg": 60.0, "fim_seg": 70.0},
        ],
    )
    await _inicio(short_id)

    assert not [t for t in leitor.pedidos[-1][1] if 20.0 < t < 60.0]


@pytest.mark.asyncio
async def test_sem_rosto_fica_no_centro_e_a_tela_recebe_o_motivo(fabrica, leitor):
    leitor.centros = []
    short_id = await _novo()

    assert await _inicio(short_id) == CENTRO_DE_HOJE
    rosto = (await palco_shorts.plano_desenhavel(short_id))["rosto"]
    assert rosto["estado"] == "no_centro"
    assert "0 de 12 quadros" in rosto["motivo"]


@pytest.mark.asyncio
async def test_detector_fora_do_ar_nao_derruba_e_tenta_de_novo(fabrica, leitor):
    leitor.falha = True
    short_id = await _novo()
    assert await _inicio(short_id) == CENTRO_DE_HOJE

    leitor.falha = False
    assert await _inicio(short_id) == 192


@pytest.mark.asyncio
async def test_sem_bruto_em_disco_fica_no_centro(fabrica, leitor, monkeypatch):
    monkeypatch.setattr(rosto_no_palco, "_achar_bruto", lambda corte: None)
    short_id = await _novo()

    assert await _inicio(short_id) == CENTRO_DE_HOJE
    assert "bruto" in (await palco_shorts.plano_desenhavel(short_id))["rosto"]["motivo"]


@pytest.mark.asyncio
async def test_a_faixa_verde_do_recorte_segura_a_janela(fabrica, leitor):
    leitor.centros, leitor.livre = [0.05], (0.1, 1.0)
    short_id = await _novo()

    assert await _inicio(short_id) == 246  # 10% de 2442, no par seguinte
    assert (await palco_shorts.plano_desenhavel(short_id))["rosto"]["estado"] == "no_limite"


@pytest.mark.asyncio
async def test_o_palco_herdado_do_corte_tambem_acompanha(fabrica, leitor):
    """RN-10/RN-11: nada do palco padrão é copiado para o trecho."""
    async with fabrica() as db:
        db.add(
            LayoutPreset(
                id="palco",
                nome="Longe",
                tipo="palco_short",
                payload=json.dumps({"arranjo": "pessoa_em_janela"}),
            )
        )
        await db.commit()
    await palco_shorts.escolher_palco_padrao("c1", "palco")
    criado = await shorts_servico.criar_manual("c1", inicio_seg=10.0, fim_seg=40.0)

    assert await _inicio(criado["id"]) == 192
    async with fabrica() as db:
        assert (await db.get(Short, criado["id"])).arranjo_palco == ""


@pytest.mark.asyncio
async def test_sem_palco_nao_ha_o_que_acompanhar(fabrica, leitor):
    async with fabrica() as db:
        (await db.get(Corte, "c1")).layout_youtube = "{}"
        await db.commit()
    criado = await shorts_servico.criar_manual("c1", inicio_seg=10.0, fim_seg=40.0)

    assert (await palco_shorts.plano_desenhavel(criado["id"]))["rosto"] is None
    assert leitor.pedidos == []
