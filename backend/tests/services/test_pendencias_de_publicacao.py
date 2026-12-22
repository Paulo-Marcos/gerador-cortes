"""RN-54, do pedido HTTP que a tela manda até o banco e de volta (#579).

Passa pela rota de propósito: assim o teste cobre também a ligação dela com o
serviço, e apagar a chamada de uma ou de outro derruba um caso daqui.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from app.models import Corte, PublicacaoShort
from app.routers import shorts_lote as rota_do_lote
from app.routers.errors import registrar_tratadores
from app.services import pendencias_de_publicacao, publicacao_lote
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from tests.services.test_trava_de_capa_nos_caminhos import ambiente  # noqa: F401

AGORA = datetime(2026, 12, 22, 12, 0)
ROTA = "/api/shorts/lote/pendencias"
COLUNAS = [c.name for c in PublicacaoShort.__table__.columns]


def _ha(dias: float) -> datetime:
    return AGORA - timedelta(days=dias)


class Fila:
    """O que a tela faz: lê a lista, dispensa e retoma. O relógio é o do teste."""

    def __init__(self, fabrica, cliente) -> None:
        self.fabrica = fabrica
        self.cliente = cliente

    async def semear(self, **campos) -> str:
        padrao = {
            "id": "r1",
            "alvo_id": "s1",
            "plataforma": "tiktok",
            "estado": "sua_vez",
            "lote_id": "antigo",
            "detalhe": "a aba esta pronta",
            "criado_em": _ha(2),
            "atualizado_em": _ha(2),
        }
        async with self.fabrica() as db, db.begin():
            db.add(PublicacaoShort(**(padrao | campos)))
        return campos.get("id", "r1")

    async def registro(self, pendencia_id: str = "r1") -> dict:
        async with self.fabrica() as db:
            linha = await db.get(PublicacaoShort, pendencia_id)
            return {nome: getattr(linha, nome) for nome in COLUNAS}

    def ler(self) -> dict:
        resposta = self.cliente.get(ROTA)
        assert resposta.status_code == 200, resposta.text
        return resposta.json()

    def ids(self) -> tuple[list[str], list[str]]:
        lista = self.ler()
        return [p["id"] for p in lista["vivas"]], [p["id"] for p in lista["fora"]]

    def pedir(self, gesto: str, pendencia_id: str = "r1"):
        return self.cliente.post(f"{ROTA}/{pendencia_id}/{gesto}")


@pytest.fixture
def fila(ambiente, monkeypatch):  # noqa: F811
    monkeypatch.setattr(pendencias_de_publicacao, "_agora", lambda: AGORA)
    app = FastAPI()
    app.include_router(rota_do_lote.router, prefix="/api/shorts")
    registrar_tratadores(app)
    return Fila(ambiente.fabrica, TestClient(app, raise_server_exceptions=False))


@pytest.mark.asyncio
async def test_a_pendencia_chega_a_tela_com_nome_rede_e_idade(fila):
    await fila.semear(criado_em=_ha(5.5))

    assert fila.ler() == {
        "prazo_dias": 14,
        "vivas": [
            {
                "id": "r1",
                "lote_id": "antigo",
                "alvo_tipo": "short",
                "alvo_id": "s1",
                "plataforma": "tiktok",
                "plataforma_rotulo": "TikTok",
                "rotulo": "Trecho 1",
                "estado": "sua_vez",
                "detalhe": "a aba esta pronta",
                "agendado_para": "",
                "idade_dias": 5,
                "retomada": False,
                "situacao": "viva",
            }
        ],
        "fora": [],
    }


@pytest.mark.asyncio
async def test_a_fila_mostra_so_pendencia_viva(fila):
    await fila.semear(id="nova", alvo_id="s1", plataforma="tiktok", criado_em=_ha(13))
    await fila.semear(id="limite", alvo_id="s2", plataforma="tiktok", criado_em=_ha(14))
    await fila.semear(id="vencida", alvo_id="s1", plataforma="instagram_reels", criado_em=_ha(15))
    await fila.semear(id="velha", alvo_id="s2", plataforma="instagram_reels", criado_em=_ha(40))

    vivas, fora = fila.ids()

    assert vivas == ["limite", "nova"]
    assert fora == ["vencida", "velha"]
    assert {p["situacao"] for p in fila.ler()["fora"]} == {"vencida"}


@pytest.mark.asyncio
@pytest.mark.parametrize("estado", ["aguardando", "preparando", "sua_vez", "conferir"])
async def test_o_envio_interrompido_tambem_e_pendencia(fila, estado):
    await fila.semear(estado=estado)
    assert fila.ids() == (["r1"], [])


@pytest.mark.asyncio
@pytest.mark.parametrize("estado", ["publicado", "erro", "pulado", "cancelado"])
async def test_o_que_terminou_nao_e_pendencia(fila, estado):
    await fila.semear(estado=estado)
    assert fila.ids() == ([], [])


@pytest.mark.asyncio
async def test_ler_a_fila_nao_grava_nada_na_vencida(fila):
    await fila.semear(criado_em=_ha(40), agendado_para=_ha(20))
    antes = await fila.registro()

    assert fila.ids() == ([], ["r1"])

    assert await fila.registro() == antes


@pytest.mark.asyncio
async def test_agendada_para_depois_nao_vence_e_mostra_a_data(fila):
    await fila.semear(criado_em=_ha(40), agendado_para=_ha(-3))

    (viva,) = fila.ler()["vivas"]

    assert viva["idade_dias"] == 40
    assert "/12/2026 as " in viva["agendado_para"]


@pytest.mark.asyncio
async def test_dispensar_tira_da_fila_sem_mexer_no_envio(fila):
    await fila.semear(agendado_para=_ha(-3))
    antes = await fila.registro()

    resposta = fila.pedir("dispensar")

    assert resposta.status_code == 200
    assert resposta.json()["vivas"] == []
    assert [p["situacao"] for p in resposta.json()["fora"]] == ["dispensada"]
    depois = await fila.registro()
    mudou = {nome for nome in COLUNAS if antes[nome] != depois[nome]}
    assert mudou - {"atualizado_em"} == {"dispensada_em"}
    assert depois["dispensada_em"] == AGORA


@pytest.mark.asyncio
@pytest.mark.parametrize("dispensada_em", [None, _ha(1)], ids=["vencida", "dispensada"])
async def test_retomar_devolve_a_fila_com_o_prazo_recomecado(fila, monkeypatch, dispensada_em):
    await fila.semear(criado_em=_ha(40), dispensada_em=dispensada_em)
    assert fila.ids() == ([], ["r1"])

    resposta = fila.pedir("retomar")

    assert resposta.status_code == 200
    (viva,) = resposta.json()["vivas"]
    assert (viva["situacao"], viva["retomada"], viva["idade_dias"]) == ("viva", True, 40)
    assert resposta.json()["fora"] == []
    # O prazo é novo: 14 dias depois ainda está na fila, no 15º vence outra vez.
    for dias, esperado in ((14, (["r1"], [])), (15, ([], ["r1"]))):
        depois = AGORA + timedelta(days=dias)
        monkeypatch.setattr(pendencias_de_publicacao, "_agora", lambda quando=depois: quando)
        assert fila.ids() == esperado


@pytest.mark.asyncio
@pytest.mark.parametrize("gesto", ["dispensar", "retomar"])
async def test_gesto_no_que_nao_existe_ou_ja_terminou_e_recusado(fila, gesto):
    await fila.semear(estado="publicado", publicado_em=_ha(1))
    antes = await fila.registro()

    assert fila.pedir(gesto, "sumiu").status_code == 404
    assert fila.pedir(gesto).status_code == 400
    assert await fila.registro() == antes


@pytest.mark.asyncio
async def test_o_mesmo_video_na_mesma_rede_aparece_uma_vez_pelo_mais_novo(fila):
    await fila.semear(id="velha", criado_em=_ha(40))
    await fila.semear(id="nova", criado_em=_ha(1))
    assert fila.ids() == (["nova"], [])

    # Dispensar a nova não pode trazer a velha de volta.
    fila.pedir("dispensar", "nova")
    assert fila.ids() == ([], ["nova"])


@pytest.mark.asyncio
async def test_some_quando_o_video_foi_publicado_depois(fila):
    await fila.semear(criado_em=_ha(5))
    await fila.semear(id="r2", estado="publicado", criado_em=_ha(3), publicado_em=_ha(3))
    assert fila.ids() == ([], [])


@pytest.mark.asyncio
async def test_republicar_e_pendencia_mesmo_com_publicacao_antiga(fila):
    await fila.semear(id="r2", estado="publicado", criado_em=_ha(9), publicado_em=_ha(9))
    await fila.semear(criado_em=_ha(5))
    assert fila.ids() == (["r1"], [])


@pytest.mark.asyncio
@pytest.mark.parametrize(("subiu_ha", "vivas"), [(1, []), (9, ["r1"])])
async def test_o_corte_que_subiu_pelo_botao_avulso_sai_da_fila(fila, subiu_ha, vivas):
    await fila.semear(alvo_tipo="corte", alvo_id="c1", plataforma="tiktok_horizontal")
    async with fila.fabrica() as db, db.begin():
        (await db.get(Corte, "c1")).tiktok_publicado_em = _ha(subiu_ha)
    assert fila.ids() == (vivas, [])


@pytest.mark.asyncio
async def test_video_apagado_nao_e_pendencia(fila):
    await fila.semear(alvo_id="apagado")
    assert fila.ids() == ([], [])


@pytest.mark.asyncio
async def test_o_publiquei_tira_da_fila(fila):
    await fila.semear(criado_em=_ha(40))

    resposta = fila.cliente.post(
        "/api/shorts/lote/confirmar", json={"alvo_id": "s1", "plataforma": "tiktok"}
    )

    assert resposta.status_code == 200
    assert fila.ids() == ([], [])


@pytest.mark.asyncio
async def test_o_lote_em_curso_nao_vence_nem_se_dispensa(ambiente, fila, monkeypatch):  # noqa: F811
    await ambiente.dar_capa()
    lote = await publicacao_lote.criar(
        alvos=[("short", "s1")], plataformas=[publicacao_lote.Plataforma.TIKTOK]
    )
    (pendencia_id,) = [item.registro_id for item in lote.itens]
    muito_depois = datetime.utcnow() + timedelta(days=60)
    monkeypatch.setattr(pendencias_de_publicacao, "_agora", lambda: muito_depois)

    assert fila.ids() == ([], [])
    assert fila.pedir("dispensar", pendencia_id).status_code == 400
    assert fila.pedir("retomar", pendencia_id).status_code == 400

    for raia in ambiente.raias:
        await raia
    async with fila.fabrica() as db:
        estado = await db.scalar(select(PublicacaoShort.estado))
    assert estado == "publicado"


@pytest.mark.asyncio
async def test_a_vigilia_que_termina_nao_desfaz_a_dispensa(fila):
    """O robô regrava o estado ao largar a aba; a dispensa mora em coluna própria."""
    await fila.semear()
    fila.pedir("dispensar")
    item = publicacao_lote.ItemDoLote(
        alvo_tipo="short",
        alvo_id="s1",
        plataforma=publicacao_lote.Plataforma.TIKTOK,
        rotulo="Trecho 1",
        registro_id="r1",
    )

    await publicacao_lote._mudar(item, publicacao_lote.EstadoItem.SUA_VEZ, detalhe="fechou")

    assert fila.ids() == ([], ["r1"])


def test_o_relogio_de_verdade_e_utc_sem_fuso():
    assert pendencias_de_publicacao._agora().tzinfo is None
