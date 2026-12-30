"""RN-84: o vídeo enviado avulso ao TikTok horizontal também ocupa a vaga dele.

O robô marcava a data no TikTok e o app não a guardava: dois avulsos seguidos recebiam a
mesma hora, e o lote seguinte marcava outro vídeo em cima dela.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from app import database
from app.core import channel_paths
from app.domain.publicacao.agendamento import Agendamento
from app.domain.publicacao.publicacao import Plataforma
from app.domain.publicacao.tiktok_studio import Passo, RoteiroInterrompido
from app.models import Base, Corte, Projeto, PublicacaoShort, StatusCorte
from app.routers import shorts as rota_shorts
from app.services import (
    avulso_na_fila,
    janela_do_robo,
    liberacao_publicacao,
    pendencias_de_publicacao,
    publicacao_no_tiktok,
    registro_do_lote,
    tiktok_studio,
)
from app.services import escalonamento_do_lote as svc
from app.services.fila_agendada import horarios_marcados
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

HORIZONTAL = Plataforma.TIKTOK_HORIZONTAL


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
        for n in (1, 2):
            db.add(
                Corte(
                    id=f"c{n}",
                    projeto_id="p1",
                    numero=n,
                    inicio_seg=0.0,
                    fim_seg=60.0,
                    status=StatusCorte.PROCESSADO,
                )
            )
    yield factory
    await engine.dispose()


@pytest.fixture
def robo(monkeypatch):
    """O navegador de mentira: `robo.desfecho` diz como o roteiro termina."""

    class Robo:
        desfecho: dict | Exception = {"publicado": True}
        operador_publica = False

    async def subir(**_kwargs):
        if isinstance(Robo.desfecho, Exception):
            raise Robo.desfecho
        return dict(Robo.desfecho)

    async def aguardar(**_kwargs):
        return Robo.operador_publica

    tarefas = []
    monkeypatch.setattr(tiktok_studio, "subir_assistido", subir)
    monkeypatch.setattr(tiktok_studio, "aguardar_publicacao", aguardar)
    monkeypatch.setattr(
        publicacao_no_tiktok, "fire_and_forget", lambda tarefa, name="": tarefas.append(tarefa)
    )
    Robo.vigilias = tarefas
    yield Robo
    for tarefa in tarefas:
        tarefa.close()


async def _proxima_vaga() -> datetime:
    (linha,) = await svc.prever([("corte", "avulso")], [HORIZONTAL])
    return datetime.fromisoformat(linha.agendar_para).astimezone()


async def _enviar(corte_id: str, quando: datetime | None) -> None:
    await publicacao_no_tiktok.publicar_assistido(
        {"titulo": "T", "video": "v.mp4", "plataforma": HORIZONTAL.value},
        corte_id=corte_id,
        agendamento=Agendamento(quando) if quando else None,
        publicar_sozinho=True,
    )


async def _registros(banco) -> list[PublicacaoShort]:
    async with banco() as db:
        return list(await db.scalars(select(PublicacaoShort).order_by(PublicacaoShort.criado_em)))


async def _marcados() -> list[datetime]:
    return await horarios_marcados(HORIZONTAL.value, datetime.now(UTC) - timedelta(days=1))


@pytest.mark.asyncio
@pytest.mark.parametrize("desfecho", [{"publicado": True}, {"publicado": False}])
async def test_dois_avulsos_seguidos_recebem_horas_diferentes(banco, robo, desfecho):
    """Vale para o que o robô publicou e para a aba que espera o operador."""
    robo.desfecho = desfecho
    primeira = await _proxima_vaga()
    await _enviar("c1", primeira)

    segunda = await _proxima_vaga()

    assert segunda > primeira
    assert await _marcados() == [primeira]


@pytest.mark.asyncio
async def test_o_avulso_que_falha_no_meio_nao_ocupa_vaga(banco, robo):
    robo.desfecho = RoteiroInterrompido(Passo.LEGENDA, "a página mudou")
    vaga = await _proxima_vaga()

    with pytest.raises(RoteiroInterrompido):
        await _enviar("c1", vaga)

    assert await _registros(banco) == []
    assert await _proxima_vaga() == vaga


@pytest.mark.asyncio
async def test_parar_depois_do_clique_segura_a_vaga_e_pede_conferencia(banco, robo):
    """O post pode ter saído: soltar a vaga marcaria outro vídeo em cima dele."""
    robo.desfecho = RoteiroInterrompido(Passo.PUBLICAR, "a página não respondeu")
    vaga = await _proxima_vaga()

    with pytest.raises(RoteiroInterrompido):
        await _enviar("c1", vaga)

    (registro,) = await _registros(banco)
    assert registro.estado == "conferir" and registro.publicado_em is None
    assert await _marcados() == [vaga]


@pytest.mark.asyncio
async def test_o_publicado_na_hora_conta_no_dia_e_nao_marca_data(banco, robo):
    antes = datetime.utcnow()

    await _enviar("c1", None)

    (registro,) = await _registros(banco)
    assert registro.estado == "publicado" and registro.agendado_para is None
    assert registro.publicado_em >= antes
    assert len(await _marcados()) == 1


@pytest.mark.asyncio
async def test_a_vigilia_que_ve_a_publicacao_encerra_a_mesma_linha(banco, robo):
    robo.desfecho, robo.operador_publica = {"publicado": False}, True
    vaga = await _proxima_vaga()
    await _enviar("c1", vaga)
    assert [p["alvo_id"] for p in (await pendencias_de_publicacao.listar())["vivas"]] == ["c1"]

    await robo.vigilias.pop()

    (registro,) = await _registros(banco)
    assert registro.estado == "publicado" and registro.detalhe == ""
    assert await _marcados() == [vaga]
    assert (await pendencias_de_publicacao.listar())["vivas"] == []


@pytest.mark.asyncio
async def test_a_aba_fechada_sem_publicar_espera_o_operador_e_o_dispensar_solta_a_vaga(banco, robo):
    robo.desfecho = {"publicado": False}
    vaga = await _proxima_vaga()
    await _enviar("c1", vaga)
    await robo.vigilias.pop()
    (pendencia,) = (await pendencias_de_publicacao.listar())["vivas"]

    await pendencias_de_publicacao.dispensar(pendencia["id"])

    assert await _marcados() == []
    assert await _proxima_vaga() == vaga


@pytest.mark.asyncio
async def test_o_publiquei_da_linha_encerra_a_pendencia(banco, robo):
    robo.desfecho = {"publicado": False}
    vaga = await _proxima_vaga()
    await _enviar("c1", vaga)

    await rota_shorts.confirmar_tiktok_horizontal("c1")

    (registro,) = await _registros(banco)
    assert registro.estado == "publicado"
    assert registro.detalhe == registro_do_lote.CONFIRMADO_A_MAO
    assert await _marcados() == [vaga]


@pytest.mark.asyncio
async def test_o_corte_liberado_volta_a_poder_subir_no_lote(banco, robo):
    """O lote pula o que já saiu; liberar (D-566) precisa valer para ele também."""
    await _enviar("c1", await _proxima_vaga())
    assert await registro_do_lote.ja_publicados(["c1"]) == {"c1": {HORIZONTAL.value}}

    await liberacao_publicacao.liberar_publicacao("c1", "tiktok")

    assert await registro_do_lote.ja_publicados(["c1"]) == {}
    assert await _marcados() == []


@pytest.mark.asyncio
async def test_a_vaga_e_reservada_enquanto_o_robo_sobe(banco, robo, monkeypatch):
    """O upload leva minutos: outro avulso, outra tela ou um lote já veem a hora ocupada."""
    vaga = await _proxima_vaga()
    vistos = {}

    async def subir(**_kwargs):
        vistos["marcados"] = await _marcados()
        vistos["pendencias"] = (await pendencias_de_publicacao.listar())["vivas"]
        return {"publicado": True}

    monkeypatch.setattr(tiktok_studio, "subir_assistido", subir)
    await _enviar("c1", vaga)

    assert vistos == {"marcados": [vaga], "pendencias": []}


@pytest.mark.asyncio
async def test_o_app_que_caiu_no_meio_deixa_a_conferencia_na_fila(banco, monkeypatch):
    await avulso_na_fila.reservar("c1", Agendamento(await _proxima_vaga()))
    monkeypatch.setattr(avulso_na_fila, "_subindo", set())  # reiniciou

    (pendencia,) = (await pendencias_de_publicacao.listar())["vivas"]

    assert pendencia["detalhe"] == avulso_na_fila.SEM_FIM


async def _linha_antiga(banco, estado: str) -> None:
    async with banco() as db, db.begin():
        db.add(
            PublicacaoShort(
                id="antiga",
                alvo_tipo="corte",
                alvo_id="c1",
                plataforma=HORIZONTAL.value,
                estado=estado,
                lote_id="l1",
                criado_em=datetime.utcnow() - timedelta(days=2),
                agendado_para=datetime.utcnow() + timedelta(days=5),
            )
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("estado", ["erro", "cancelado", "pulado"])
async def test_o_publiquei_nao_ressuscita_a_data_do_envio_que_falhou(banco, estado):
    await _linha_antiga(banco, estado)

    await rota_shorts.confirmar_tiktok_horizontal("c1")

    antiga, nova = await _registros(banco)
    assert antiga.estado == estado and antiga.publicado_em is None
    assert nova.estado == "publicado" and nova.agendado_para is None


@pytest.mark.asyncio
@pytest.mark.parametrize("ordem", ["o clique antes", "a aba antes"])
@pytest.mark.parametrize("estado", ["erro", "sua_vez"])
async def test_o_publiquei_e_a_vigilia_juntos_contam_um_post(banco, robo, estado, ordem):
    await _linha_antiga(banco, estado)
    robo.desfecho, robo.operador_publica = {"publicado": False}, True
    vaga = await _proxima_vaga()
    await _enviar("c1", vaga)

    passos = [lambda: rota_shorts.confirmar_tiktok_horizontal("c1"), robo.vigilias.pop]
    if ordem == "a aba antes":
        await passos[1]()
        await passos[0]()
        await passos[0]()  # clicado duas vezes
    else:
        await passos[0]()
        await passos[1]()

    antiga, deste = await _registros(banco)
    assert antiga.publicado_em is None
    assert deste.estado == "publicado" and await _marcados() == [vaga]
    # Quem fechou primeiro fica: o segundo não reescreve a hora nem o motivo.
    a_mao = ordem == "o clique antes"
    assert deste.detalhe == (registro_do_lote.CONFIRMADO_A_MAO if a_mao else "")


@pytest.mark.asyncio
async def test_o_publiquei_durante_o_envio_nao_e_desfeito_pela_aba(banco, robo, monkeypatch):
    async def subir(**_kwargs):
        await rota_shorts.confirmar_tiktok_horizontal("c1")
        return {"publicado": False}

    monkeypatch.setattr(tiktok_studio, "subir_assistido", subir)
    await _enviar("c1", await _proxima_vaga())

    (registro,) = await _registros(banco)
    assert registro.estado == "publicado"


@pytest.mark.asyncio
async def test_a_marca_que_falhou_deixa_a_conferencia_na_fila(banco, robo, monkeypatch):
    """O robô publicou e o banco caiu na hora de marcar: a linha não fica presa em "subindo"."""

    async def falhar(_corte_id):
        raise RuntimeError("banco ocupado")

    monkeypatch.setattr(publicacao_no_tiktok, "marcar_corte_publicado", falhar)
    with pytest.raises(RuntimeError):
        await _enviar("c1", await _proxima_vaga())

    (pendencia,) = (await pendencias_de_publicacao.listar())["vivas"]
    assert pendencia["detalhe"] == avulso_na_fila.SEM_FIM


@pytest.mark.asyncio
async def test_a_aba_que_publica_depois_de_liberar_volta_a_ocupar_a_vaga(banco, robo):
    robo.desfecho, robo.operador_publica = {"publicado": False}, True
    vaga = await _proxima_vaga()
    await _enviar("c1", vaga)
    await rota_shorts.confirmar_tiktok_horizontal("c1")
    await liberacao_publicacao.liberar_publicacao("c1", "tiktok")

    await robo.vigilias.pop()

    assert [r.estado for r in await _registros(banco)] == ["publicado"]
    assert await _marcados() == [vaga]


@pytest.mark.asyncio
async def test_depois_de_liberar_o_publiquei_nao_traz_a_data_antiga(banco, robo):
    await _enviar("c1", await _proxima_vaga())
    await liberacao_publicacao.liberar_publicacao("c1", "tiktok")

    await rota_shorts.confirmar_tiktok_horizontal("c1")

    assert [r.estado for r in await _registros(banco)] == ["cancelado", "publicado"]
    assert [q for q in await _marcados() if q > datetime.now(UTC)] == []


@pytest.mark.asyncio
async def test_liberar_solta_tambem_o_envio_que_ficou_esperando(banco, robo):
    robo.desfecho = {"publicado": False}
    await _enviar("c1", await _proxima_vaga())
    await robo.vigilias.pop()
    robo.desfecho = {"publicado": True}
    await _enviar("c1", await _proxima_vaga())

    await liberacao_publicacao.liberar_publicacao("c1", "tiktok")

    assert await _marcados() == []
    assert (await pendencias_de_publicacao.listar())["vivas"] == []


@pytest.mark.asyncio
async def test_banco_fora_nao_derruba_o_envio_que_ja_saiu(banco, robo, monkeypatch):
    def fora():
        raise OSError("disco cheio")

    monkeypatch.setattr(avulso_na_fila, "AsyncSessionLocal", fora)

    await _enviar("c1", await _proxima_vaga())

    async with banco() as db:
        assert (await db.get(Corte, "c1")).tiktok_publicado_em is not None
