"""RN-84: o short vertical enviado avulso pelo robô do TikTok também ocupa a vaga dele.

O corte horizontal já ocupava. O short passava pelo mesmo robô sem deixar registro: a data
marcada no TikTok não contava na fila, e nada impedia um segundo envio do mesmo vídeo.
"""

from __future__ import annotations

import sys
from contextlib import suppress
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from app import database
from app.core import channel_paths
from app.domain.compartilhado.erros import PedidoInvalido
from app.domain.publicacao.publicacao import Plataforma
from app.domain.publicacao.tiktok_studio import Passo, RoteiroInterrompido
from app.models import Base, Corte, Projeto, PublicacaoShort, Short, StatusCorte
from app.routers import shorts as rota_shorts
from app.services import (
    avulso_na_fila,
    janela_do_robo,
    pendencias_de_publicacao,
    publicacao_lote,
    publicacao_no_tiktok,
    registro_do_lote,
    tiktok_studio,
)
from app.services import escalonamento_do_lote as svc
from app.services.canal.escalonamento_settings import resolver_parametros
from app.services.fila_agendada import horarios_marcados
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

VERTICAL, HORIZONTAL = Plataforma.TIKTOK, Plataforma.TIKTOK_HORIZONTAL


@pytest_asyncio.fixture
async def banco(monkeypatch, tmp_path):
    monkeypatch.setattr(channel_paths, "settings_db_path", lambda: tmp_path / "settings.db")
    monkeypatch.setattr(channel_paths, "active_channel_root", lambda: tmp_path / "canal-a")
    monkeypatch.setattr(publicacao_no_tiktok, "_VIGIADOS", set())
    monkeypatch.setattr(avulso_na_fila, "_subindo", set())
    monkeypatch.setattr(avulso_na_fila, "_na_aba", {})
    monkeypatch.setattr(janela_do_robo, "mostrar", lambda _perfil: True)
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
    async with factory() as db, db.begin():
        db.add(Projeto(id="p1", youtube_url="u"))
        db.add(
            Corte(
                id="c1",
                projeto_id="p1",
                numero=1,
                inicio_seg=0.0,
                fim_seg=60.0,
                status=StatusCorte.PROCESSADO,
            )
        )
        for n in (1, 2):
            db.add(Short(id=f"s{n}", corte_id="c1", numero=n, inicio_seg=0.0, fim_seg=30.0))
    yield factory
    await engine.dispose()


@pytest.fixture
def robo(monkeypatch):
    """O navegador de mentira: `robo.desfecho` diz como o roteiro termina."""

    class Robo:
        desfecho: dict | Exception = {"publicado": True}
        operador_publica = False
        vigilias: list = []
        subidas = 0
        marcas: list = []

    async def subir(**kwargs):
        Robo.subidas += 1
        Robo.marcas.append(kwargs["marca"])
        if isinstance(Robo.desfecho, Exception):
            raise Robo.desfecho
        return dict(Robo.desfecho)

    async def aguardar(**kwargs):
        Robo.marcas.append(kwargs["marca"])
        return Robo.operador_publica

    async def pacote(_alvo_id, plataforma="tiktok_horizontal", **_kwargs):
        return {"titulo": "T", "video": "v.mp4", "capa": "c.jpg", "plataforma": plataforma}

    monkeypatch.setattr(tiktok_studio, "subir_assistido", subir)
    monkeypatch.setattr(tiktok_studio, "aguardar_publicacao", aguardar)
    monkeypatch.setattr(rota_shorts, "publicar", pacote)
    monkeypatch.setattr(rota_shorts, "publicar_corte_no_tiktok", pacote)
    monkeypatch.setattr(
        publicacao_no_tiktok, "fire_and_forget", lambda t, name="": Robo.vigilias.append(t)
    )
    yield Robo
    for tarefa in Robo.vigilias:
        tarefa.close()


async def _proxima_vaga(rede: Plataforma = VERTICAL) -> datetime:
    alvo = "short" if rede is VERTICAL else "corte"
    (linha,) = await svc.prever([(alvo, "novo")], [rede])
    return datetime.fromisoformat(linha.agendar_para).astimezone()


def _pedido(quando: datetime | None) -> rota_shorts.AssistidoRequest:
    agendar = quando.strftime("%Y-%m-%dT%H:%M") if quando else ""
    return rota_shorts.AssistidoRequest(agendar_para=agendar, publicar_sozinho=True)


async def _enviar(short_id: str, quando: datetime | None = None) -> dict:
    return await rota_shorts.assistido_tiktok_do_short(short_id, _pedido(quando))


async def _registros(banco) -> list[PublicacaoShort]:
    async with banco() as db:
        return list(await db.scalars(select(PublicacaoShort).order_by(PublicacaoShort.criado_em)))


async def _marcados(rede: Plataforma = VERTICAL) -> list[datetime]:
    return await horarios_marcados(rede.value, datetime.now(UTC) - timedelta(days=1))


async def _pendencias() -> list[dict]:
    return (await pendencias_de_publicacao.listar())["vivas"]


@pytest.mark.asyncio
@pytest.mark.parametrize("desfecho", [{"publicado": True}, {"publicado": False}])
async def test_dois_shorts_avulsos_seguidos_recebem_horas_diferentes(banco, robo, desfecho):
    robo.desfecho = desfecho
    primeira = await _proxima_vaga()
    await _enviar("s1", primeira)

    segunda = await _proxima_vaga()
    await _enviar("s2", segunda)

    assert segunda > primeira
    assert await _marcados() == [primeira, segunda]
    assert {(r.alvo_tipo, r.plataforma) for r in await _registros(banco)} == {("short", "tiktok")}


@pytest.mark.asyncio
async def test_a_vaga_e_reservada_enquanto_o_robo_sobe(banco, robo, monkeypatch):
    vaga = await _proxima_vaga()
    vistos = {}

    async def subir(**_kwargs):
        vistos["marcados"] = await _marcados()
        vistos["pendencias"] = await _pendencias()
        return {"publicado": True}

    monkeypatch.setattr(tiktok_studio, "subir_assistido", subir)
    await _enviar("s1", vaga)

    assert vistos == {"marcados": [vaga], "pendencias": []}


@pytest.mark.asyncio
async def test_o_que_falha_no_meio_solta_a_vaga(banco, robo):
    robo.desfecho = RoteiroInterrompido(Passo.LEGENDA, "a página mudou")

    with pytest.raises(HTTPException):
        await _enviar("s1", await _proxima_vaga())

    assert await _registros(banco) == []


@pytest.mark.asyncio
async def test_parar_depois_do_clique_segura_a_vaga_e_pede_conferencia(banco, robo):
    robo.desfecho = RoteiroInterrompido(Passo.PUBLICAR, "sem confirmação")
    vaga = await _proxima_vaga()

    with pytest.raises(HTTPException):
        await _enviar("s1", vaga)

    (pendencia,) = await _pendencias()
    assert pendencia["detalhe"] == avulso_na_fila.CONFERIR_NA_ABA
    assert await _marcados() == [vaga]
    assert len(robo.vigilias) == 1


@pytest.mark.asyncio
async def test_a_aba_que_o_operador_publica_encerra_a_pendencia(banco, robo):
    robo.desfecho, robo.operador_publica = {"publicado": False}, True
    vaga = await _proxima_vaga()

    resposta = await _enviar("s1", vaga)
    (pendencia,) = await _pendencias()
    await robo.vigilias.pop()

    assert resposta["vigiando"] is True
    assert pendencia["detalhe"] == avulso_na_fila.ESPERA_NA_ABA
    (registro,) = await _registros(banco)
    assert registro.estado == "publicado" and registro.publicado_em is not None
    assert await _pendencias() == [] and await _marcados() == [vaga]


@pytest.mark.asyncio
async def test_o_publiquei_da_fila_e_a_vigilia_contam_um_post_so(banco, robo):
    robo.desfecho, robo.operador_publica = {"publicado": False}, True
    await _enviar("s1", await _proxima_vaga())

    await publicacao_lote.confirmar("s1", VERTICAL)
    await robo.vigilias.pop()

    (registro,) = await _registros(banco)
    assert registro.detalhe == registro_do_lote.CONFIRMADO_A_MAO


async def _falha_no_lote(banco, estado: str) -> datetime:
    """Um envio do s1 que não foi ao ar, com a data que ele tinha. Nasce agora."""
    data = datetime.utcnow().replace(microsecond=0) + timedelta(days=5)
    async with banco() as db, db.begin():
        db.add(
            PublicacaoShort(
                id="falhou",
                alvo_tipo="short",
                alvo_id="s1",
                plataforma=VERTICAL.value,
                estado=estado,
                lote_id="l1",
                agendado_para=data,
            )
        )
    return data.replace(tzinfo=UTC).astimezone()


@pytest.mark.asyncio
@pytest.mark.parametrize("ordem", ["o clique antes", "a aba antes"])
@pytest.mark.parametrize("falha", ["antes do envio", "com a aba aberta"])
@pytest.mark.parametrize("estado", ["erro", "cancelado", "pulado"])
async def test_o_publiquei_nao_reabre_o_envio_que_falhou(banco, robo, estado, falha, ordem):
    """Com um envio que falhou no lote, o clique e a aba continuam falando do mesmo post."""
    robo.desfecho, robo.operador_publica = {"publicado": False}, True
    vaga = await _proxima_vaga()
    if falha == "antes do envio":
        await _falha_no_lote(banco, estado)
    await _enviar("s1", vaga)
    if falha == "com a aba aberta":
        await _falha_no_lote(banco, estado)

    if ordem == "o clique antes":
        await publicacao_lote.confirmar("s1", VERTICAL)
        await robo.vigilias.pop()
    else:
        await robo.vigilias.pop()
        await publicacao_lote.confirmar("s1", VERTICAL)

    assert await registro_do_lote.publicados_hoje(VERTICAL) == 1
    assert await _marcados() == [vaga]


@pytest.mark.asyncio
@pytest.mark.parametrize("estado", ["erro", "cancelado"])
@pytest.mark.parametrize("url", ["", "https://www.tiktok.com/@canal/video/2"])
async def test_o_republicado_que_falhou_e_saiu_a_mao_conta_como_post_novo(banco, robo, estado, url):
    """Os dois posts existem (RN-84), e o link é do novo, não do antigo."""
    await _enviar("s1")
    data = await _falha_no_lote(banco, estado)

    await publicacao_lote.confirmar("s1", VERTICAL, url=url)

    antigo, novo = await _registros(banco)
    assert (novo.id, novo.estado, novo.url or "") == ("falhou", "publicado", url)
    assert not antigo.url
    assert data in await _marcados()
    assert await registro_do_lote.publicados_hoje(VERTICAL) == 2


@pytest.mark.asyncio
async def test_o_publiquei_repetido_depois_de_o_robo_falhar_conta_um_post_so(banco):
    """Clicado durante o envio; o robô falhou em seguida, e o painel ofereceu o botão de novo."""
    await _falha_no_lote(banco, "erro")
    async with banco() as db, db.begin():
        (await db.get(PublicacaoShort, "falhou")).publicado_em = datetime.utcnow()

    await publicacao_lote.confirmar("s1", VERTICAL)

    assert len(await _registros(banco)) == 1
    assert await registro_do_lote.publicados_hoje(VERTICAL) == 1


@pytest.mark.asyncio
async def test_o_link_dado_depois_vai_para_o_post_que_ja_saiu(banco, robo):
    await _enviar("s1")
    await _falha_no_lote(banco, "pulado")  # o lote o pulou por já ter saído

    await publicacao_lote.confirmar("s1", VERTICAL, url="https://www.tiktok.com/@canal/video/1")

    publicado, pulado = await _registros(banco)
    assert publicado.url.endswith("/1") and pulado.estado == "pulado"


@pytest.mark.asyncio
@pytest.mark.parametrize("estado", ["erro", "cancelado", "pulado"])
async def test_sem_post_nenhum_o_publiquei_fecha_o_que_falhou(banco, estado):
    await _falha_no_lote(banco, estado)

    await publicacao_lote.confirmar("s1", VERTICAL)

    (registro,) = await _registros(banco)
    assert registro.estado == "publicado"


@pytest.mark.asyncio
async def test_a_vigilia_olha_a_aba_deste_short(banco, robo):
    """Sem a etiqueta, a aba de outro vídeo marcaria este como publicado."""
    robo.desfecho = {"publicado": False}
    await _enviar("s1")
    await robo.vigilias.pop()

    da_subida, da_vigilia = robo.marcas
    assert da_subida and da_subida == da_vigilia


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("desfecho", "estado"),
    [
        ({"publicado": True}, "publicado"),
        ({"publicado": False}, "sua_vez"),
        (RoteiroInterrompido(Passo.PUBLICAR, "sem confirmação"), "conferir"),
    ],
)
async def test_sem_a_reserva_o_fim_do_envio_grava_o_short(
    banco, robo, monkeypatch, desfecho, estado
):
    async def sem_gravar(*_args):
        return "r1"

    monkeypatch.setattr(avulso_na_fila, "reservar", sem_gravar)
    robo.desfecho = desfecho
    with suppress(HTTPException):
        await _enviar("s1", await _proxima_vaga())

    (registro,) = await _registros(banco)
    assert (registro.alvo_tipo, registro.plataforma) == ("short", "tiktok")
    assert registro.estado == estado


@pytest.mark.asyncio
async def test_a_vigilia_do_corte_continua_marcando_o_corte(banco, robo):
    robo.desfecho, robo.operador_publica = {"publicado": False}, True
    await rota_shorts.assistido_tiktok_horizontal("c1", _pedido(None))
    await robo.vigilias.pop()

    async with banco() as db:
        assert (await db.get(Corte, "c1")).tiktok_publicado_em is not None


@pytest.mark.asyncio
async def test_dispensar_solta_a_vaga(banco, robo):
    robo.desfecho = {"publicado": False}
    await _enviar("s1", await _proxima_vaga())
    await robo.vigilias.pop()

    (pendencia,) = await _pendencias()
    await pendencias_de_publicacao.dispensar(pendencia["id"])

    assert await _marcados() == []


@pytest.mark.asyncio
async def test_o_mesmo_short_nao_abre_duas_abas(banco, robo):
    robo.desfecho = {"publicado": False}
    await _enviar("s1", await _proxima_vaga())

    with pytest.raises(PedidoInvalido, match="Este short já está numa aba"):
        await _enviar("s1", await _proxima_vaga())
    assert robo.subidas == 1

    await robo.vigilias.pop()  # a aba fechou: pode tentar de novo
    await _enviar("s1", await _proxima_vaga())
    assert robo.subidas == 2


@pytest.mark.asyncio
async def test_o_segundo_envio_durante_o_upload_e_recusado(banco, robo, monkeypatch):
    recusas = []

    async def subir(**_kwargs):
        with pytest.raises(PedidoInvalido) as recusa:
            await _enviar("s1")
        recusas.append(recusa.value)
        return {"publicado": True}

    monkeypatch.setattr(tiktok_studio, "subir_assistido", subir)
    await _enviar("s1", await _proxima_vaga())

    assert len(recusas) == 1 and len(await _registros(banco)) == 1


@pytest.mark.asyncio
async def test_sem_a_reserva_a_vigilia_ainda_grava_o_short_publicado(banco, robo):
    """O banco falhou no envio inteiro: o post visto na aba entra como short, sem data."""
    robo.operador_publica = True
    publicacao_no_tiktok.vigiar_short("s1", "marca")
    await robo.vigilias.pop()

    assert await registro_do_lote.ja_publicados(["s1"]) == {"s1": {"tiktok"}}


@pytest.mark.asyncio
async def test_o_short_publicado_avulso_nao_volta_como_novo_no_lote(banco, robo):
    await _enviar("s1")

    assert await registro_do_lote.ja_publicados(["s1"]) == {"s1": {"tiktok"}}
    assert await registro_do_lote.publicados_hoje(VERTICAL) == 1


@pytest.mark.asyncio
async def test_o_short_nao_marca_o_corte_nem_ocupa_a_fila_do_horizontal(banco, robo):
    """A marca do corte libera a limpeza do MP4 horizontal (RN-16): o short não a dá."""
    robo.desfecho, robo.operador_publica = {"publicado": False}, True
    await _enviar("s1", await _proxima_vaga())
    await robo.vigilias.pop()

    async with banco() as db:
        assert (await db.get(Corte, "c1")).tiktok_publicado_em is None
    assert await _marcados(HORIZONTAL) == []


@pytest.mark.asyncio
async def test_banco_fora_nao_derruba_o_envio(banco, robo, monkeypatch):
    def fora():
        raise RuntimeError("banco ocupado")

    monkeypatch.setattr(avulso_na_fila, "AsyncSessionLocal", fora)

    assert (await _enviar("s1", await _proxima_vaga()))["publicado"] is True


async def _horas_da_fila_grande_do_horizontal() -> list[datetime]:
    linhas = await svc.prever([("corte", f"x{n}") for n in range(40)], [HORIZONTAL])
    return [datetime.fromisoformat(x.agendar_para).astimezone() for x in linhas if x.agendar_para]


@pytest.mark.asyncio
async def test_a_fila_grande_do_horizontal_se_afasta_do_short_avulso(banco, robo):
    """As duas filas do TikTok são da mesma conta: o extra de uma fica longe do post da outra."""
    normais = resolver_parametros(HORIZONTAL.value).blocos
    antes = await _horas_da_fila_grande_do_horizontal()
    extra = next(h for h in antes if f"{h:%H:%M}" not in normais and h.date() > min(antes).date())

    await _enviar("s1", extra)

    depois = await _horas_da_fila_grande_do_horizontal()
    assert min(abs(h - extra) for h in depois) >= timedelta(minutes=30)
