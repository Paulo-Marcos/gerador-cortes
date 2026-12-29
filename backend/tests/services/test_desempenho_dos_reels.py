"""RN-87: a leitura diária dos Reels, com a Meta de mentira atendendo por HTTP.

O dublê responde no lugar da rede (`MockTransport`), e não no das funções: assim o teste
vê a URL que sairia e o que o log guardaria — é por ali que um token vaza.
"""

from __future__ import annotations

import asyncio
import logging
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from app.infrastructure import instagram_graph
from app.models import Base, LeituraDoReel, PublicacaoShort, ReelDoInstagram
from app.routers import desempenho_dos_reels as rota
from app.services import conta_do_destino, instagram_api, reels_publicados
from app.services import desempenho_dos_reels as svc
from app.services.desempenho_dos_reels import Situacao
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

TOKEN = "IGAAfalso"
CONTA = "1784"
_ClienteReal = httpx.Client


def _ha(dias: float) -> datetime:
    return datetime.utcnow() - timedelta(days=dias)


class _Meta:
    """A conta de mentira: os posts, os números e as recusas programadas."""

    def __init__(self) -> None:
        self.pedidos: list[httpx.Request] = []
        self.conta = CONTA
        self.posts: list[dict] = []
        self.views: dict[str, int] = {}
        self.recusas: dict[str, dict] = {}
        self.por_pagina = 50

    def reel(self, midia: str, dias: float, views: int = 100, **campos) -> None:
        quando = _ha(dias).replace(tzinfo=UTC).strftime("%Y-%m-%dT%H:%M:%S+0000")
        self.posts.append(
            {
                "id": midia,
                "media_type": "VIDEO",
                "permalink": f"https://www.instagram.com/reel/{midia}/",
                "timestamp": quando,
                **campos,
            }
        )
        self.views[midia] = views

    def responder(self, pedido: httpx.Request) -> httpx.Response:
        self.pedidos.append(pedido)
        recurso = pedido.url.path.split("/", 2)[2]  # sem a versão da API
        if recurso == "me":
            return httpx.Response(200, json={"user_id": self.conta, "username": "canal"})
        if recurso == f"{CONTA}/media":
            return self._pagina(int(pedido.url.params.get("after") or 0))
        midia = recurso.split("/")[0]
        erro = self.recusas.get(midia) or self.recusas.get("*")
        if erro:
            return httpx.Response(400, json={"error": erro})
        dados = [{"name": "views", "values": [{"value": self.views[midia]}]}]
        dados.append({"name": "reach", "total_value": {"value": 7}})
        return httpx.Response(200, json={"data": dados})

    def _pagina(self, inicio: int) -> httpx.Response:
        fim = inicio + self.por_pagina
        corpo: dict = {"data": self.posts[inicio:fim]}
        if fim < len(self.posts):
            corpo["paging"] = {
                "cursors": {"after": str(fim)},
                "next": f"https://graph.instagram.com/x?access_token={TOKEN}",
            }
        return httpx.Response(200, json=corpo)

    def lidos(self) -> list[str]:
        return [p.url.path.split("/")[2] for p in self.pedidos if p.url.path.endswith("/insights")]


@pytest.fixture
def meta(monkeypatch):
    falsa = _Meta()
    monkeypatch.setattr(
        instagram_graph.httpx,
        "Client",
        lambda **kw: _ClienteReal(transport=httpx.MockTransport(falsa.responder), **kw),
    )
    monkeypatch.setattr(instagram_api, "configurado", lambda: True)
    monkeypatch.setattr(instagram_api, "token_atual", lambda: TOKEN)
    monkeypatch.setattr(conta_do_destino, "conta_gravada", lambda destino: CONTA)
    monkeypatch.setattr(svc.sincronizacao, "canal_no_disco", svc.sincronizacao.canal_do_processo)
    monkeypatch.setattr(svc, "_ultima_parada", None)
    return falsa


@pytest_asyncio.fixture
async def banco(tmp_path, monkeypatch):
    engine = create_async_engine(f"sqlite+aiosqlite:///{(tmp_path / 'reels.db').as_posix()}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    fabrica = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(svc, "AsyncSessionLocal", fabrica)
    monkeypatch.setattr(reels_publicados, "AsyncSessionLocal", fabrica)
    yield fabrica
    await engine.dispose()


async def _todos(banco, modelo):
    async with banco() as db:
        return list(await db.scalars(select(modelo)))


async def _gravar(banco, *linhas):
    async with banco() as db, db.begin():
        db.add_all(linhas)


def _publicacao(alvo: str, url: str, numero: int = 1) -> PublicacaoShort:
    return PublicacaoShort(
        id=f"p{numero}", alvo_id=alvo, plataforma="instagram_reels", estado="publicado", url=url
    )


class TestLeitura:
    @pytest.mark.asyncio
    async def test_guarda_a_hora_e_os_numeros_de_cada_reel(self, meta, banco):
        meta.reel("m1", dias=2, views=321)
        await svc.ler_reels()

        [reel] = await _todos(banco, ReelDoInstagram)
        [leitura] = await _todos(banco, LeituraDoReel)
        assert (reel.midia_id, reel.conta_id) == ("m1", CONTA)
        assert abs(reel.publicado_em - _ha(2)) < timedelta(minutes=1)
        assert (leitura.views, leitura.alcance, leitura.curtidas) == (321, 7, None)
        assert (await svc.estado()).situacao is Situacao.OK

    @pytest.mark.asyncio
    async def test_a_hora_da_meta_vira_utc(self, meta, banco):
        meta.reel("m1", dias=2, timestamp="2099-01-01T21:00:00-0300")
        await svc.ler_reels()
        [reel] = await _todos(banco, ReelDoInstagram)
        assert reel.publicado_em == datetime(2099, 1, 2, 0, 0)

    @pytest.mark.asyncio
    async def test_foto_e_video_do_feed_ficam_de_fora(self, meta, banco):
        meta.reel("m1", dias=1)
        meta.reel("foto", dias=1, media_type="IMAGE")
        meta.reel("feed", dias=1, permalink="https://www.instagram.com/p/feed/")
        await svc.ler_reels()
        assert [r.midia_id for r in await _todos(banco, ReelDoInstagram)] == ["m1"]

    @pytest.mark.asyncio
    async def test_segue_as_paginas_ate_os_trinta_dias_e_para(self, meta, banco):
        meta.por_pagina = 1
        for i, dias in enumerate([1, 10, 31, 32]):
            meta.reel(f"m{i}", dias=dias)
        await svc.ler_reels()
        assert meta.lidos() == ["m0", "m1"]
        assert sum(p.url.path.endswith("/media") for p in meta.pedidos) == 3

    @pytest.mark.asyncio
    async def test_a_segunda_rodada_do_dia_nao_le_de_novo(self, meta, banco):
        meta.reel("m1", dias=1)
        await svc.ler_reels()
        await svc.ler_reels()
        assert meta.lidos() == ["m1"]

    @pytest.mark.asyncio
    async def test_reel_ainda_sem_views_nao_vira_zero(self, meta, banco):
        meta.reel("m1", dias=0.01, views=None)
        await svc.ler_reels()
        assert await _todos(banco, LeituraDoReel) == []
        assert (await svc.estado()).situacao is Situacao.OK

    @pytest.mark.asyncio
    async def test_post_fora_do_formato_nao_para_a_rodada(self, meta, banco):
        meta.posts += [{"id": "sem-hora"}, {"id": "x", "timestamp": "ontem"}]
        meta.reel("m1", dias=1)
        await svc.ler_reels()
        assert [r.midia_id for r in await _todos(banco, ReelDoInstagram)] == ["m1"]
        assert (await svc.estado()).mensagem == ""


class TestLaco:
    @pytest.mark.asyncio
    async def test_repete_a_rodada(self, monkeypatch):
        rodadas = []

        async def rodada():
            rodadas.append(1)

        monkeypatch.setattr(svc, "ESPERA_INICIAL_SEG", 0)
        monkeypatch.setattr(svc, "INTERVALO_SEG", 0.01)
        monkeypatch.setattr(svc, "ler_reels", rodada)
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(svc.ler_periodicamente(), timeout=0.3)
        assert len(rodadas) >= 3

    @pytest.mark.asyncio
    async def test_banco_ocupado_ao_ler_a_conta_nao_mata_o_laco(self, meta, banco, monkeypatch):
        leituras = []

        def conta(_destino):
            leituras.append(1)
            if len(leituras) == 1:
                raise sqlite3.OperationalError("database is locked")
            return CONTA

        meta.reel("m1", dias=1)
        monkeypatch.setattr(conta_do_destino, "conta_gravada", conta)
        monkeypatch.setattr(svc, "ESPERA_INICIAL_SEG", 0)
        monkeypatch.setattr(svc, "INTERVALO_SEG", 0.01)
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(svc.ler_periodicamente(), timeout=1)
        assert meta.lidos() == ["m1"]

    def test_o_boot_o_dispara(self):
        fonte = (Path(__file__).resolve().parents[2] / "app" / "main.py").read_text("utf-8")
        assert "fire_and_forget(desempenho_dos_reels.ler_periodicamente()" in fonte

    def test_o_intervalo_e_de_um_dia(self):
        assert svc.INTERVALO_SEG == 24 * 3600


class TestConta:
    @pytest.mark.asyncio
    async def test_token_de_outra_conta_nao_le_nada(self, meta, banco):
        meta.conta = "9999"
        meta.reel("m1", dias=1)
        await svc.ler_reels()
        assert [p.url.path.split("/")[-1] for p in meta.pedidos] == ["me"]
        assert (await svc.estado()).situacao is Situacao.CONTA_DIVERGENTE

    @pytest.mark.asyncio
    async def test_canal_sem_conta_gravada_nao_usa_o_token(self, meta, banco, monkeypatch):
        """`token_atual` copiaria o token do `.env` para a pasta de um canal que não é dele."""
        monkeypatch.setattr(conta_do_destino, "conta_gravada", lambda destino: "")
        monkeypatch.setattr(instagram_api, "token_atual", lambda: pytest.fail("usou o token"))
        await svc.ler_reels()
        assert meta.pedidos == []
        assert (await svc.estado()).situacao is Situacao.SEM_CONTA

    @pytest.mark.asyncio
    async def test_canal_trocado_sem_reiniciar_nao_mistura_os_bancos(
        self, meta, banco, monkeypatch
    ):
        monkeypatch.setattr(svc.sincronizacao, "canal_no_disco", lambda: "outro-canal")
        await svc.ler_reels()
        assert meta.pedidos == []
        assert (await svc.estado()).situacao is Situacao.CANAL_TROCADO

    @pytest.mark.asyncio
    async def test_sem_token_a_tela_nao_diz_nada(self, meta, banco, monkeypatch):
        monkeypatch.setattr(instagram_api, "configurado", lambda: False)
        await svc.ler_reels()
        estado = await svc.estado()
        assert (estado.situacao, estado.mensagem) == (Situacao.SEM_TOKEN, "")

    @pytest.mark.asyncio
    async def test_reel_da_conta_antiga_nao_conta_para_a_nova(self, meta, banco):
        velho = ReelDoInstagram(midia_id="v", conta_id="antiga", publicado_em=_ha(10))
        await _gravar(
            banco,
            velho,
            LeituraDoReel(midia_id="v", lido_em=_ha(3), views=5),
        )
        assert await svc.medir_reels() == []
        assert (await svc.estado()).ultima_leitura_em is None


class TestRecusas:
    @pytest.mark.asyncio
    async def test_sem_permissao_para_logo_e_diz_o_que_falta(self, meta, banco):
        for i in range(6):
            meta.reel(f"m{i}", dias=1)
        meta.recusas["*"] = {"code": 10, "message": "Application does not have permission"}
        await svc.ler_reels()
        estado = await svc.estado()
        assert estado.situacao is Situacao.FALTA_PERMISSAO
        assert "instagram_business_manage_insights" in estado.mensagem
        assert len(meta.lidos()) == svc.RECUSAS_PARA_DESISTIR

    @pytest.mark.asyncio
    async def test_um_reel_recusado_nao_impede_os_outros(self, meta, banco):
        meta.reel("m1", dias=1)
        meta.reel("m2", dias=1)
        meta.recusas["m1"] = {"code": 10, "message": "Not enough viewers"}
        await svc.ler_reels()
        assert [x.midia_id for x in await _todos(banco, LeituraDoReel)] == ["m2"]
        estado = await svc.estado()
        assert estado.situacao is Situacao.OK
        assert "1 de 2 Reels" in estado.mensagem

    @pytest.mark.asyncio
    async def test_recusa_de_um_novo_com_os_outros_ja_lidos_nao_e_falta_de_permissao(
        self, meta, banco
    ):
        meta.reel("m1", dias=1)
        await svc.ler_reels()
        meta.reel("m2", dias=0.1)
        meta.recusas["m2"] = {"code": 10, "message": "Not enough viewers"}
        await svc.ler_reels()
        estado = await svc.estado()
        assert estado.situacao is Situacao.OK
        assert "1 de 1 Reels" in estado.mensagem

    @pytest.mark.asyncio
    async def test_a_conta_dos_nao_lidos_inclui_os_que_nem_foram_pedidos(self, meta, banco):
        meta.reel("lido", dias=1)
        await svc.ler_reels()
        for i in range(5):
            meta.reel(f"m{i}", dias=1)
            meta.recusas[f"m{i}"] = {"code": 10, "message": "x"}
        await svc.ler_reels()
        assert "5 de 5 Reels" in (await svc.estado()).mensagem

    @pytest.mark.asyncio
    async def test_limite_de_uso_para_de_perguntar_e_aparece(self, meta, banco):
        for i in range(5):
            meta.reel(f"m{i}", dias=1)
        meta.recusas["m1"] = {"code": 4, "message": "Application request limit reached"}
        await svc.ler_reels()
        assert meta.lidos() == ["m0", "m1"]
        assert (await svc.estado()).situacao is Situacao.LIMITE_DE_USO

    @pytest.mark.asyncio
    async def test_aviso_da_conta_antiga_some_com_a_conta_nova(self, meta, banco, monkeypatch):
        meta.conta = "9999"
        await svc.ler_reels()
        assert (await svc.estado()).situacao is Situacao.CONTA_DIVERGENTE
        monkeypatch.setattr(conta_do_destino, "conta_gravada", lambda destino: "9999")
        assert (await svc.estado()).situacao is Situacao.OK

    @pytest.mark.asyncio
    async def test_token_vencido_para_na_primeira(self, meta, banco):
        meta.reel("m1", dias=1)
        meta.reel("m2", dias=1)
        meta.recusas["*"] = {"code": 190, "message": "Session has expired"}
        await svc.ler_reels()
        assert (await svc.estado()).situacao is Situacao.TOKEN_RECUSADO
        assert meta.lidos() == ["m1"]

    @pytest.mark.asyncio
    async def test_sem_rede_diz_que_tenta_de_novo_e_depois_se_cura(self, meta, banco, monkeypatch):
        def sem_rede(_pedido):
            raise httpx.ConnectError("sem rede")

        with monkeypatch.context() as m:
            m.setattr(meta, "responder", sem_rede)
            m.setattr(
                instagram_graph.httpx,
                "Client",
                lambda **kw: _ClienteReal(transport=httpx.MockTransport(sem_rede), **kw),
            )
            await svc.ler_reels()
        estado = await svc.estado()
        assert estado.situacao is Situacao.FALHOU
        assert "tenta de novo" in estado.mensagem
        await svc.ler_reels()
        assert (await svc.estado()).situacao is Situacao.OK

    @pytest.mark.asyncio
    async def test_defeito_do_app_nao_e_posto_na_conta_do_instagram(self, meta, banco, monkeypatch):
        async def quebrado(*_):
            raise RuntimeError("banco travado")

        monkeypatch.setattr(svc, "_guardar_reels", quebrado)
        await svc.ler_reels()
        estado = await svc.estado()
        assert estado.situacao is Situacao.FALHOU
        assert "erro no app" in estado.mensagem


class TestSegredo:
    @pytest.mark.asyncio
    async def test_o_token_nao_vai_na_url_nem_no_log(self, meta, banco, caplog):
        caplog.set_level(logging.DEBUG)
        meta.por_pagina = 1
        meta.reel("m1", dias=1)
        meta.reel("m2", dias=2)
        await svc.ler_reels()
        assert len(meta.pedidos) == 5
        assert all(TOKEN not in str(p.url) for p in meta.pedidos)
        assert all(p.headers["Authorization"] == f"Bearer {TOKEN}" for p in meta.pedidos)
        assert TOKEN not in caplog.text

    @pytest.mark.asyncio
    async def test_recusa_que_repete_o_token_nao_o_leva_adiante(self, meta, banco, caplog):
        caplog.set_level(logging.DEBUG)
        meta.reel("m1", dias=1)
        meta.recusas["*"] = {"code": 1, "message": f"Malformed access token {TOKEN}"}
        await svc.ler_reels()
        resposta = await rota.ver_desempenho_dos_reels()
        assert resposta.situacao is Situacao.FALHOU
        assert TOKEN not in resposta.model_dump_json() + caplog.text
        with pytest.raises(instagram_graph.ErroDoInstagram) as recusa:
            instagram_graph._resposta(httpx.Response(400, json={"error": meta.recusas["*"]}))
        assert TOKEN not in str(recusa.value)
        assert recusa.value.codigo == 1

    def test_recusa_fora_do_formato_ainda_e_recusa(self):
        corpo = {"error": {"code": "abc", "message": {"url": f"?access_token%3D{TOKEN}"}}}
        with pytest.raises(instagram_graph.ErroDoInstagram) as recusa:
            instagram_graph._resposta(httpx.Response(400, json=corpo))
        assert recusa.value.codigo == 0
        assert TOKEN not in str(recusa.value)

    @pytest.mark.asyncio
    async def test_so_le_nunca_escreve_na_conta(self, meta, banco):
        meta.reel("m1", dias=1)
        await svc.ler_reels()
        assert {p.method for p in meta.pedidos} == {"GET"}


class TestLigacaoComOShort:
    @pytest.mark.asyncio
    async def test_o_publicado_pela_api_ja_nasce_ligado(self, meta, banco):
        resultado = {"video_id": "m1", "url": ""}  # sem permalink: o link não ligaria
        await reels_publicados.anotar_reel_publicado(resultado, CONTA, "short-1")
        meta.reel("m1", dias=1)
        await svc.ler_reels()
        [reel] = await _todos(banco, ReelDoInstagram)
        assert (reel.short_id, reel.permalink) == (
            "short-1",
            "https://www.instagram.com/reel/m1/",
        )

    @pytest.mark.asyncio
    async def test_falha_ao_anotar_nao_vira_erro_de_publicacao(self, monkeypatch):
        def quebrado():
            raise RuntimeError("banco travado")

        monkeypatch.setattr(reels_publicados, "AsyncSessionLocal", quebrado)
        await reels_publicados.anotar_reel_publicado({"video_id": "m1", "url": ""}, CONTA, "s")

    @pytest.mark.asyncio
    async def test_antigo_liga_so_com_o_mesmo_link(self, meta, banco):
        meta.reel("m1", dias=1)
        meta.reel("m2", dias=1)
        await _gravar(
            banco,
            _publicacao("short-1", "https://www.instagram.com/reel/m1", 1),
            _publicacao("short-2", "", 2),
        )
        await svc.ler_reels()
        ligacoes = {r.midia_id: r.short_id for r in await _todos(banco, ReelDoInstagram)}
        assert ligacoes == {"m1": "short-1", "m2": ""}

    @pytest.mark.asyncio
    async def test_link_em_dois_shorts_nao_prova_nada(self, meta, banco):
        meta.reel("m1", dias=1)
        link = "https://www.instagram.com/reel/m1/"
        await _gravar(banco, _publicacao("a", link, 1), _publicacao("b", link, 2))
        await svc.ler_reels()
        [reel] = await _todos(banco, ReelDoInstagram)
        assert reel.short_id == ""


@pytest.mark.asyncio
async def test_o_estado_separa_medidos_aguardando_e_sem_medida(meta, banco):
    def lido(midia, dias, views):
        return LeituraDoReel(midia_id=midia, lido_em=_ha(dias), views=views)

    for midia, dias in [("medido", 10), ("novo", 2), ("velho", 20)]:
        meta.reel(midia, dias=dias)
        quando = _ha(dias)
        await _gravar(banco, ReelDoInstagram(midia_id=midia, conta_id=CONTA, publicado_em=quando))
    await _gravar(banco, lido("medido", 4, 100), lido("medido", 2, 300))  # aos 6 e aos 8 dias
    await _gravar(banco, lido("novo", 1, 9), lido("velho", 1, 900))

    [medido] = await svc.medir_reels()
    assert (medido.midia_id, medido.views) == ("medido", 200)
    estado = await svc.estado()
    assert (estado.medidos, estado.aguardando, estado.sem_medida) == (1, 1, 1)
    assert estado.arquivo_do_token.endswith("instagram_token.json")


@pytest.mark.asyncio
async def test_o_botao_dispara_a_leitura_em_fundo(meta, banco, monkeypatch):
    disparadas = []
    monkeypatch.setattr(
        rota, "fire_and_forget", lambda tarefa, name: (tarefa.close(), disparadas.append(name))
    )
    resposta = await rota.ler_desempenho_dos_reels()
    assert resposta.lendo is True
    assert disparadas == ["reels-agora"]
