"""O arranjo "Pessoa em janela" do gesto na tela ao que vai para o arquivo.

Escolhido no trecho ou no preset de palco do corte; a prévia e o render recebem
o mesmo quadro, e o short que não o escolheu sai como saía.
"""

import json

import pytest
import pytest_asyncio
from app.domain.short.palco_short import CANVAS
from app.models import Base, Corte, LayoutPreset, Projeto, Short
from app.services import palco_shorts as servico
from app.services import shorts as shorts_servico
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

CHAVE = "pessoa_em_janela"
CAMERA = {"x": 40, "y": 140, "w": 1840, "h": 814}
JANELA = {"x": 0, "y": 352, "w": 1080, "h": 1080}


@pytest_asyncio.fixture
async def fabrica(monkeypatch):
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    fabrica = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(servico, "AsyncSessionLocal", fabrica)
    monkeypatch.setattr(shorts_servico, "AsyncSessionLocal", fabrica)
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
                layout_youtube=json.dumps({"crop_facecam": CAMERA}),
            )
        )
        for numero in (1, 2):
            db.add(
                Short(id=f"s{numero}", corte_id="c1", numero=numero, inicio_seg=10.0, fim_seg=40.0)
            )
        db.add(
            LayoutPreset(
                id="palco-janela",
                nome="Longe",
                tipo="palco_short",
                payload=json.dumps({"arranjo": CHAVE}),
            )
        )
        await db.commit()
    yield fabrica
    await engine.dispose()


async def _janela(short_id: str) -> dict:
    return (await servico.resolver_para_render(short_id))["plano"].recortes[0].janela


@pytest.mark.asyncio
async def test_escolher_no_trecho_muda_so_aquele_trecho(fabrica):
    await shorts_servico.atualizar_short(
        "s1", shorts_servico.AtualizarShortDTO(arranjo_palco=CHAVE)
    )

    assert await _janela("s1") == JANELA
    assert await _janela("s2") == {"x": 0, "y": 0, "w": CANVAS.largura, "h": CANVAS.altura}


@pytest.mark.asyncio
async def test_o_preset_de_palco_do_corte_leva_o_arranjo_aos_trechos(fabrica):
    await servico.escolher_palco_padrao("c1", "palco-janela")

    assert await _janela("s1") == await _janela("s2") == JANELA
    async with fabrica() as db:
        assert (await db.get(Short, "s1")).arranjo_palco == ""  # herança, nada materializado


@pytest.mark.asyncio
async def test_a_previa_desenha_o_mesmo_quadro_do_render(fabrica):
    await servico.escolher_palco_padrao("c1", "palco-janela")

    previa = await servico.plano_desenhavel("s1")
    render = (await servico.resolver_para_render("s1"))["plano"]

    assert previa["arranjo"] == CHAVE
    assert previa["recortes"] == [{"regiao": "pessoa", **render.recortes[0].desenho}]
    assert previa["recortes"][0]["origem"] == CAMERA


# A janela que o operador já tinha ajustado para outro arranjo: retrato, quase o
# quadro todo. É o caso do canal, e o motivo de o rosto ficar em cima.
RETRATO = {"x": 40, "y": 300, "w": 1000, "h": 1560}


@pytest.mark.asyncio
async def test_o_tamanho_do_palco_padrao_nao_prende_a_janela_nova(fabrica):
    """O ajuste do preset foi feito para o arranjo dele, e não para este."""
    async with fabrica() as db:
        (await db.get(LayoutPreset, "palco-janela")).payload = json.dumps(
            {"arranjo": "cheia", "ajustes": {"pessoa": RETRATO}}
        )
        await db.commit()
    await servico.escolher_palco_padrao("c1", "palco-janela")
    await shorts_servico.atualizar_short(
        "s1", shorts_servico.AtualizarShortDTO(arranjo_palco=CHAVE)
    )

    assert await _janela("s1") == JANELA
    assert await _janela("s2") == RETRATO


@pytest.mark.asyncio
async def test_o_ajuste_feito_no_preset_de_pessoa_em_janela_vale(fabrica):
    menor = {"x": 100, "y": 500, "w": 880, "h": 700}
    async with fabrica() as db:
        (await db.get(LayoutPreset, "palco-janela")).payload = json.dumps(
            {"arranjo": CHAVE, "ajustes": {"pessoa": menor}}
        )
        await db.commit()
    await servico.escolher_palco_padrao("c1", "palco-janela")
    await shorts_servico.atualizar_short(
        "s1", shorts_servico.AtualizarShortDTO(arranjo_palco=CHAVE)
    )

    assert await _janela("s1") == await _janela("s2") == menor
