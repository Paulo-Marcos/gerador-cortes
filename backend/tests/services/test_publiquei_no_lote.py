"""D-591, RN-84: o "já publiquei" acerta o cartão do lote mesmo quando o vídeo saiu por fora.

O envio do lote parou, e o vídeo foi ao ar por outro envio. O clique não conta post de novo,
mas o cartão ficava em erro ou "sua vez", com o botão sem efeito e a vigília da aba presa.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from app import database
from app.domain.publicacao.publicacao import Plataforma
from app.domain.publicacao.ritmo_publicacao import EstadoItem
from app.models import Base, PublicacaoShort
from app.services import publicacao_lote, registro_do_lote
from app.services.fila_agendada import horarios_marcados
from app.services.itens_do_lote import JA_PUBLICADO, ItemDoLote, Lote, OpcoesDoLote
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

ALVOS = [
    pytest.param("short", Plataforma.TIKTOK, id="short-tiktok"),
    pytest.param("short", Plataforma.INSTAGRAM_REELS, id="short-instagram"),
    pytest.param("corte", Plataforma.TIKTOK_HORIZONTAL, id="corte-tiktok"),
]
AGORA = datetime.utcnow().replace(microsecond=0)


@pytest_asyncio.fixture
async def banco(monkeypatch):
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    original = database.AsyncSessionLocal
    for modulo in list(sys.modules.values()):
        if getattr(modulo, "AsyncSessionLocal", None) is original:
            monkeypatch.setattr(modulo, "AsyncSessionLocal", factory)
    yield factory
    await engine.dispose()


@pytest.fixture
def no_lote(banco, monkeypatch):
    """Põe um item no lote atual, criado há uma hora, no estado pedido."""

    async def montar(
        tipo: str, rede: Plataforma, estado: EstadoItem, *, republicar: bool = False, **linha
    ) -> ItemDoLote:
        item = ItemDoLote(
            alvo_tipo=tipo,
            alvo_id="v1",
            plataforma=rede,
            rotulo="Vídeo",
            registro_id="do-lote",
            estado=estado,
            detalhe="o robô parou",
        )
        lote = Lote("l1", AGORA, itens=[item], opcoes=OpcoesDoLote(republicar=republicar))
        monkeypatch.setattr(publicacao_lote, "_lote_atual", lote)
        await _gravar(banco, "do-lote", tipo, rede, estado, horas=1, lote_id="l1", **linha)
        return item

    return montar


async def _gravar(banco, registro_id, tipo, rede, estado, *, horas, **linha) -> None:
    async with banco() as db, db.begin():
        db.add(
            PublicacaoShort(
                id=registro_id,
                alvo_tipo=tipo,
                alvo_id="v1",
                plataforma=rede.value,
                estado=estado.value,
                criado_em=AGORA - timedelta(hours=horas),
                **linha,
            )
        )


async def _sair_por_fora(banco, tipo: str, rede: Plataforma) -> None:
    """O envio avulso começa depois do item do lote, e publica."""
    await _gravar(banco, "avulso", tipo, rede, EstadoItem.PUBLICADO, horas=0.5, publicado_em=AGORA)


async def _registros(banco) -> dict[str, PublicacaoShort]:
    async with banco() as db:
        return {r.id: r for r in await db.scalars(select(PublicacaoShort))}


@pytest.mark.asyncio
@pytest.mark.parametrize(("tipo", "rede"), ALVOS)
@pytest.mark.parametrize("estado", ["erro", "sua_vez", "conferir", "cancelado"])
async def test_o_cartao_muda_quando_o_video_ja_saiu_por_fora(banco, no_lote, tipo, rede, estado):
    item = await no_lote(tipo, rede, EstadoItem(estado), agendado_para=AGORA + timedelta(days=3))
    await _sair_por_fora(banco, tipo, rede)

    assert await publicacao_lote.confirmar("v1", rede, alvo_tipo=tipo)

    assert (item.estado, item.detalhe) == (EstadoItem.PULADO, JA_PUBLICADO)
    assert item.espera.is_set()
    registros = await _registros(banco)
    assert set(registros) == {"do-lote", "avulso"}
    assert (registros["do-lote"].estado, registros["do-lote"].publicado_em) == ("pulado", None)
    assert registros["do-lote"].detalhe == JA_PUBLICADO
    assert await registro_do_lote.publicados_hoje(rede) == 1
    assert await horarios_marcados(rede.value, datetime.now(UTC) + timedelta(days=1)) == []


@pytest.mark.asyncio
@pytest.mark.parametrize("estado", ["erro", "sua_vez"])
async def test_o_envio_do_cartao_ja_marcado_continua_sendo_ele(banco, no_lote, estado):
    """Clicado durante o envio, com o robô mudando o estado depois: é o mesmo post."""
    item = await no_lote("short", Plataforma.TIKTOK, EstadoItem(estado), publicado_em=AGORA)

    await publicacao_lote.confirmar("v1", Plataforma.TIKTOK)

    assert item.estado is EstadoItem.PUBLICADO
    assert item.espera.is_set()
    (registro,) = (await _registros(banco)).values()
    assert (registro.estado, registro.publicado_em) == ("publicado", AGORA)


@pytest.mark.asyncio
@pytest.mark.parametrize("estado", ["aguardando", "preparando"])
@pytest.mark.parametrize("avulso", ["publicado", "sua_vez"])
async def test_o_republicar_em_andamento_nao_acaba_pelo_clique_no_outro_envio(
    banco, no_lote, estado, avulso
):
    """O clique fala do avulso; o do lote ainda vai subir, e é outro post (RN-84)."""
    rede = Plataforma.TIKTOK
    item = await no_lote("short", rede, EstadoItem(estado), republicar=True)
    publicado_em = AGORA if avulso == "publicado" else None
    await _gravar(
        banco, "avulso", "short", rede, EstadoItem(avulso), horas=0.5, publicado_em=publicado_em
    )

    await publicacao_lote.confirmar("v1", rede)

    assert (item.estado, item.detalhe) == (EstadoItem(estado), "o robô parou")
    assert not item.espera.is_set()
    registros = await _registros(banco)
    assert registros["do-lote"].estado == estado
    assert registros["avulso"].estado == "publicado"
    assert await registro_do_lote.publicados_hoje(rede) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("anterior", ["preparando", "sua_vez", "publicado"])
async def test_o_republicar_na_fila_nao_acaba_pelo_clique_no_envio_anterior(
    banco, no_lote, anterior
):
    """O interrompido (RN-67) e o já publicado são mais antigos que o item que espera a vez."""
    rede = Plataforma.INSTAGRAM_REELS
    item = await no_lote("short", rede, EstadoItem.AGUARDANDO, republicar=True)
    publicado_em = AGORA - timedelta(hours=1.5) if anterior == "publicado" else None
    await _gravar(
        banco, "antes", "short", rede, EstadoItem(anterior), horas=2, publicado_em=publicado_em
    )

    await publicacao_lote.confirmar("v1", rede)

    registros = await _registros(banco)
    assert item.estado is EstadoItem.AGUARDANDO
    assert registros["do-lote"].estado == "aguardando"
    assert registros["antes"].publicado_em is not None


@pytest.mark.asyncio
@pytest.mark.parametrize("avulso", ["publicado", "sua_vez"])
async def test_o_que_esperava_a_vez_e_ja_saiu_por_fora_deixa_o_lote_terminar(
    banco, no_lote, avulso
):
    """A raia parou no vídeo anterior; sem "Republicar", este não sobe de novo."""
    rede = Plataforma.TIKTOK
    item = await no_lote("short", rede, EstadoItem.AGUARDANDO)
    publicado_em = AGORA if avulso == "publicado" else None
    await _gravar(
        banco, "avulso", "short", rede, EstadoItem(avulso), horas=0.5, publicado_em=publicado_em
    )

    await publicacao_lote.confirmar("v1", rede)

    assert item.estado is EstadoItem.PULADO
    assert publicacao_lote.lote_atual().terminou
    assert await registro_do_lote.publicados_hoje(rede) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("estado", ["aguardando", "erro"])
async def test_sem_outro_envio_o_clique_fecha_o_do_cartao(banco, no_lote, estado):
    item = await no_lote("short", Plataforma.TIKTOK, EstadoItem(estado))

    await publicacao_lote.confirmar("v1", Plataforma.TIKTOK)

    (registro,) = (await _registros(banco)).values()
    assert item.estado is EstadoItem.PUBLICADO
    assert registro.publicado_em is not None


@pytest.mark.asyncio
async def test_o_cartao_com_post_proprio_nao_vira_pulado_por_um_avulso_mais_novo(banco, no_lote):
    """Marcado durante o envio, e publicado de novo por fora: os dois posts existem."""
    item = await no_lote("short", Plataforma.TIKTOK, EstadoItem.ERRO, publicado_em=AGORA)
    await _sair_por_fora(banco, "short", Plataforma.TIKTOK)

    await publicacao_lote.confirmar("v1", Plataforma.TIKTOK)

    assert item.estado is EstadoItem.PUBLICADO
    assert (await _registros(banco))["do-lote"].estado == "publicado"


@pytest.mark.asyncio
async def test_o_clique_no_item_ja_publicado_nao_apaga_o_recado(banco, no_lote):
    """O recado diz, por exemplo, que o Reels longo largou a data (RN-46)."""
    recado = "publicado na hora no Instagram Reels"
    rede = Plataforma.INSTAGRAM_REELS
    item = await no_lote("short", rede, EstadoItem.PUBLICADO, publicado_em=AGORA, detalhe=recado)
    item.detalhe = recado

    await publicacao_lote.confirmar("v1", rede)

    assert item.detalhe == recado
    assert (await _registros(banco))["do-lote"].detalhe == recado


@pytest.mark.asyncio
@pytest.mark.parametrize("com_outro_lote", [False, True])
async def test_o_republicar_que_o_reinicio_interrompeu_conta_ao_sair_a_mao(
    banco, no_lote, monkeypatch, com_outro_lote
):
    """Ele não sobe mais sozinho: é a pendência da Fila (RN-54), e o clique fala dela."""
    rede = Plataforma.TIKTOK
    antes = AGORA - timedelta(days=1)
    await _gravar(
        banco, "antigo", "short", rede, EstadoItem.PUBLICADO, horas=25, publicado_em=antes
    )
    await _gravar(banco, "orfa", "short", rede, EstadoItem.AGUARDANDO, horas=2, lote_id="morto")
    if com_outro_lote:
        await no_lote("short", Plataforma.INSTAGRAM_REELS, EstadoItem.AGUARDANDO)
    else:
        monkeypatch.setattr(publicacao_lote, "_lote_atual", None)

    await publicacao_lote.confirmar("v1", rede)

    registros = await _registros(banco)
    assert registros["orfa"].estado == "publicado"
    assert registros["orfa"].publicado_em is not None
    assert registros["antigo"].publicado_em == antes


@pytest.mark.asyncio
async def test_o_que_espera_a_vez_vale_mais_que_o_que_falhou(banco, no_lote):
    rede = Plataforma.TIKTOK
    item = await no_lote("short", rede, EstadoItem.AGUARDANDO)
    await _gravar(banco, "falhou", "short", rede, EstadoItem.ERRO, horas=0.5)

    await publicacao_lote.confirmar("v1", rede)

    assert item.estado is EstadoItem.PUBLICADO
    assert (await _registros(banco))["falhou"].estado == "erro"


@pytest.mark.asyncio
async def test_o_pulado_depois_da_publicacao_nao_vira_post(banco, no_lote):
    rede = Plataforma.TIKTOK
    saiu_em = AGORA - timedelta(hours=1.5)
    await _gravar(
        banco, "antes", "short", rede, EstadoItem.PUBLICADO, horas=2, publicado_em=saiu_em
    )
    item = await no_lote("short", rede, EstadoItem.PULADO)

    await publicacao_lote.confirmar("v1", rede)

    assert item.estado is EstadoItem.PULADO
    assert (await _registros(banco))["do-lote"].publicado_em is None


@pytest.mark.asyncio
async def test_o_republicado_que_falhou_segue_contando_como_post_novo(banco, no_lote):
    rede = Plataforma.INSTAGRAM_REELS
    antes = AGORA - timedelta(days=1)
    await _gravar(
        banco, "antigo", "short", rede, EstadoItem.PUBLICADO, horas=25, publicado_em=antes
    )
    item = await no_lote("short", rede, EstadoItem.ERRO)

    await publicacao_lote.confirmar("v1", rede)

    assert item.estado is EstadoItem.PUBLICADO
    registros = await _registros(banco)
    assert registros["do-lote"].publicado_em is not None
    assert registros["antigo"].publicado_em == antes


@pytest.mark.asyncio
async def test_o_clique_nao_mexe_no_cartao_de_outra_rede(banco, no_lote):
    item = await no_lote("short", Plataforma.INSTAGRAM_REELS, EstadoItem.ERRO)
    await _sair_por_fora(banco, "short", Plataforma.TIKTOK)

    await publicacao_lote.confirmar("v1", Plataforma.TIKTOK)

    assert item.estado is EstadoItem.ERRO and not item.espera.is_set()
