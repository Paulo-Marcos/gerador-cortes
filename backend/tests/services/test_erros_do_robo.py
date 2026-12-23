"""RN-55, do envio que falha até a contagem que a tela lê (#580).

O lote, o envio avulso e a rota são os de verdade; de mentira, só o Chrome. Apagar a
ligação entre dois deles derruba um caso daqui.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta, timezone

import pytest
from app.domain.publicacao import business_suite_reels, instagram_reels, tiktok_studio
from app.domain.publicacao.agendamento import Agendamento
from app.domain.publicacao.conta_do_destino import ContaDivergente
from app.domain.publicacao.publicacao import ModoPublicacao, Plataforma
from app.domain.publicacao.ritmo_publicacao import EstadoItem
from app.infrastructure.instagram_graph import ErroDoInstagram
from app.models import ErroDoRobo, PublicacaoShort
from app.routers import shorts as rota_shorts
from app.services import conta_do_destino, erros_do_robo, publicacao_lote, publicacao_no_tiktok
from app.services import publicacao_destinos as destinos
from app.services.causa_do_erro_do_robo import limpar_mensagem
from sqlalchemy import select

from tests.services import robo_de_teste
from tests.services.test_trava_de_capa_nos_caminhos import ambiente, cliente  # noqa: F401
from tests.test_schema_no_boot_d701 import _banco_antigo, _boot

# Terça, 22/12/2026, meio-dia em UTC; o operador está em Brasília.
AGORA = datetime(2026, 12, 22, 12, 0)
BRASILIA = timezone(timedelta(hours=-3))
ROTA = "/api/shorts/lote/erros"
_ASSISTIR = rota_shorts._assistir_no_tiktok

# (alvo, rede, com data, URL que o robô abre): cada rede com robô, e os dois caminhos do
# Instagram, que com data vai pelo Business Suite.
CAMINHOS = [
    pytest.param(("short", "s1"), Plataforma.TIKTOK, False, id="tiktok"),
    pytest.param(("corte", "c1"), Plataforma.TIKTOK_HORIZONTAL, False, id="tiktok-horizontal"),
    pytest.param(("short", "s1"), Plataforma.INSTAGRAM_REELS, False, id="instagram"),
    pytest.param(("short", "s1"), Plataforma.INSTAGRAM_REELS, True, id="business-suite"),
]
caminhos = pytest.mark.parametrize(("alvo", "rede", "com_data"), CAMINHOS)


@pytest.fixture
def chrome(monkeypatch):
    return robo_de_teste.instalar(monkeypatch)


@pytest.fixture
def app(ambiente, chrome, cliente, monkeypatch):  # noqa: F811
    """O ambiente da trava de capa, com o robô do TikTok avulso de verdade e o relógio parado."""
    monkeypatch.setattr(rota_shorts, "_assistir_no_tiktok", _ASSISTIR)
    monkeypatch.setattr(erros_do_robo, "_agora", lambda: AGORA)
    monkeypatch.setattr(
        erros_do_robo, "_no_fuso_local", lambda q: q.replace(tzinfo=UTC).astimezone(BRASILIA)
    )
    monkeypatch.setattr(publicacao_no_tiktok, "_VIGIADOS", set())
    ambiente.chrome = chrome
    ambiente.cliente = cliente
    return ambiente


async def rodar(app, alvo, rede, com_data=False):
    await app.dar_capa()
    agendamento = Agendamento(datetime(2027, 1, 5, 18, 0).astimezone()) if com_data else None
    lote = await app.rodar_lote(
        [alvo],
        [rede],
        tiktok_assistido=True,
        instagram_assistido=True,
        publicar_sozinho=True,
        agendamento=agendamento,
    )
    return lote.itens[0]


async def gravados(app) -> list[tuple]:
    async with app.fabrica() as db:
        linhas = (await db.scalars(select(ErroDoRobo).order_by(ErroDoRobo.ocorrido_em))).all()
    return [
        (e.alvo_tipo, e.alvo_id, e.plataforma, e.categoria, e.resolvido_sozinho) for e in linhas
    ]


def ler(app) -> dict:
    resposta = app.cliente.get(ROTA)
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


# ─── A nova tentativa, no lote ───────────────────────────────────────────────


@pytest.mark.asyncio
@caminhos
async def test_o_navegador_que_nao_abriu_se_resolve_sem_o_operador(app, alvo, rede, com_data):
    app.chrome.nao_abre(vezes=1)

    item = await rodar(app, alvo, rede, com_data)

    assert item.estado is EstadoItem.PUBLICADO
    assert len(app.chrome.uploads) == 1
    assert await gravados(app) == [(*alvo, rede.value, "navegador", True)]


@pytest.mark.asyncio
@caminhos
async def test_repete_uma_vez_so_e_a_falha_que_fica_conta_uma_vez(app, alvo, rede, com_data):
    app.chrome.nao_abre(vezes=5)

    item = await rodar(app, alvo, rede, com_data)

    assert item.estado is EstadoItem.ERRO
    assert len(app.chrome.aberturas) == 2
    assert app.chrome.uploads == []
    assert await gravados(app) == [(*alvo, rede.value, "navegador", False)]


@pytest.mark.asyncio
@caminhos
async def test_a_conexao_recusada_tambem_vale_nova_tentativa(app, alvo, rede, com_data):
    app.chrome.falhas_ao_conectar = [RuntimeError("connect ECONNREFUSED")]

    item = await rodar(app, alvo, rede, com_data)

    assert item.estado is EstadoItem.PUBLICADO
    assert await gravados(app) == [(*alvo, rede.value, "navegador", True)]


@pytest.mark.asyncio
@caminhos
async def test_abriu_para_a_conta_e_nao_abriu_para_subir(app, alvo, rede, com_data):
    """O robô abre duas vezes por envio; a segunda ainda é antes do upload."""
    aberturas = []

    def na_segunda():
        aberturas.append(1)
        if len(aberturas) == 2:
            raise OSError("o executável não rodou")

    app.chrome.ao_abrir = na_segunda

    item = await rodar(app, alvo, rede, com_data)

    assert item.estado is EstadoItem.PUBLICADO
    assert len(app.chrome.uploads) == 1
    assert await gravados(app) == [(*alvo, rede.value, "navegador", True)]


DOMINIOS = {
    "tiktok": tiktok_studio,
    "tiktok_horizontal": tiktok_studio,
    "instagram_reels": instagram_reels,
}


class TargetClosedError(Exception):
    """O nome da classe do Playwright quando a janela morre."""


@pytest.mark.asyncio
@pytest.mark.parametrize("passo", ["ARQUIVO", "LEGENDA", "CAPA", "REVISAO"])
@caminhos
async def test_depois_do_upload_nunca_repete(app, alvo, rede, com_data, passo):
    """Nem com o navegador caindo: repetir aqui publicaria o vídeo duas vezes."""
    dominio = business_suite_reels if com_data else DOMINIOS[rede.value]
    queda = dominio.RoteiroInterrompido(dominio.Passo[passo], "a janela fechou")
    queda.__cause__ = TargetClosedError("Target closed")
    app.chrome.falhas_do_roteiro = [queda]

    item = await rodar(app, alvo, rede, com_data)

    assert item.estado is EstadoItem.ERRO
    assert len(app.chrome.uploads) == 1
    assert await gravados(app) == [(*alvo, rede.value, "navegador", False)]


@pytest.mark.asyncio
async def test_pagina_mudou_e_login_nao_repetem(app, monkeypatch):
    app.chrome.falhas_do_roteiro = [
        tiktok_studio.RoteiroInterrompido(tiktok_studio.Passo.LEGENDA, "Timeout")
    ]
    await rodar(app, ("short", "s1"), Plataforma.TIKTOK)
    assert len(app.chrome.uploads) == 1

    def outra_conta(_destino, _logada):
        raise ContaDivergente("logado em outra conta")

    monkeypatch.setattr(conta_do_destino, "conferir_conta", outra_conta)
    app.chrome.aberturas.clear()
    app.raias.clear()
    await rodar(app, ("short", "s2"), Plataforma.TIKTOK)

    assert len(app.chrome.aberturas) == 1
    assert sorted(await gravados(app)) == [
        ("short", "s1", "tiktok", "pagina_mudou", False),
        ("short", "s2", "tiktok", "login", False),
    ]


@pytest.mark.asyncio
async def test_abriu_na_segunda_e_parou_por_outro_motivo_conta_os_dois(app):
    app.chrome.nao_abre(vezes=1)
    app.chrome.falhas_do_roteiro = [
        tiktok_studio.RoteiroInterrompido(tiktok_studio.Passo.LEGENDA, "Timeout")
    ]

    await rodar(app, ("short", "s1"), Plataforma.TIKTOK)

    assert sorted(await gravados(app)) == [
        ("short", "s1", "tiktok", "navegador", True),
        ("short", "s1", "tiktok", "pagina_mudou", False),
    ]


@pytest.mark.asyncio
async def test_lote_cancelado_nao_abre_outra_janela(app):
    app.chrome.nao_abre(vezes=1)
    app.chrome.ao_abrir = lambda: publicacao_lote._lote_atual.itens[0].espera.set()

    item = await rodar(app, ("short", "s1"), Plataforma.TIKTOK)

    assert item.estado is EstadoItem.ERRO
    assert len(app.chrome.aberturas) == 1


# ─── O que o lote grava ──────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_o_item_mostra_o_caminho_e_a_tabela_guarda_sem_ele(app):
    app.chrome.nao_abre(vezes=2)

    item = await rodar(app, ("short", "s1"), Plataforma.TIKTOK)

    async with app.fabrica() as db:
        registro = await db.get(PublicacaoShort, item.registro_id)
        erro = (await db.scalars(select(ErroDoRobo))).one()
    assert erro.publicacao_id == item.registro_id
    assert item.detalhe == registro.detalhe
    assert robo_de_teste.NAO_ABRIU in item.detalhe
    assert erro.mensagem == limpar_mensagem(item.detalhe)
    assert "o Chrome nao abriu em browser" in erro.mensagem
    assert "Ana" not in erro.mensagem


@pytest.mark.asyncio
@caminhos
async def test_o_mp4_que_sumiu_conta_como_outro_nos_tres_robos(
    app, monkeypatch, alvo, rede, com_data
):
    preparar = destinos.preparar_envio

    async def e_o_arquivo_some(destino, contexto, **opcoes):
        pacote = await preparar(destino, contexto, **opcoes)
        pacote.arquivo.unlink()
        return pacote

    monkeypatch.setattr(destinos, "preparar_envio", e_o_arquivo_some)

    await rodar(app, alvo, rede, com_data)

    assert await gravados(app) == [(*alvo, rede.value, "outro", False)]


@pytest.mark.asyncio
async def test_sem_capa_e_pulado_e_nao_erro_do_robo(app):
    lote = await app.rodar_lote([("short", "s1")], [Plataforma.TIKTOK], tiktok_assistido=True)

    assert lote.itens[0].estado is EstadoItem.PULADO
    assert await gravados(app) == []


@pytest.mark.asyncio
async def test_parar_no_publicar_e_para_conferir_e_nao_erro(app, monkeypatch):
    async def nao_sei(**_opcoes):
        return False

    monkeypatch.setattr("app.services.tiktok_studio.aguardar_publicacao", nao_sei)
    app.chrome.falhas_do_roteiro = [
        tiktok_studio.RoteiroInterrompido(tiktok_studio.Passo.PUBLICAR, "sem confirmação")
    ]

    item = await rodar(app, ("short", "s1"), Plataforma.TIKTOK)

    assert item.estado is EstadoItem.CONFERIR
    assert len(app.chrome.uploads) == 1
    assert await gravados(app) == []


class _ApiQueRecusa(destinos.Destino):
    modo = ModoPublicacao.API

    def __init__(self, plataforma, erro) -> None:
        self.plataforma = plataforma
        self.erro = erro

    async def publicar(self, pacote):
        raise self.erro


def _recusar(monkeypatch, rede, erro=None):
    destino = _ApiQueRecusa(rede, erro or ErroDoInstagram("Instagram recusou (400)"))
    monkeypatch.setitem(destinos._REGISTRO, rede, destino)


@pytest.mark.asyncio
async def test_o_instagram_pela_api_conta_como_api(app, monkeypatch):
    _recusar(monkeypatch, Plataforma.INSTAGRAM_REELS)

    await app.rodar_lote([("short", "s1")], [Plataforma.INSTAGRAM_REELS])

    assert await gravados(app) == [("short", "s1", "instagram_reels", "api", False)]


@pytest.mark.asyncio
async def test_o_youtube_nao_tem_robo_e_nao_entra_na_conta(app, monkeypatch):
    _recusar(monkeypatch, Plataforma.YOUTUBE_SHORTS)

    await app.dar_capa()
    lote = await app.rodar_lote([("short", "s1")], [Plataforma.YOUTUBE_SHORTS])

    assert lote.itens[0].estado is EstadoItem.ERRO
    assert await gravados(app) == []
    assert ler(app)["recentes"] == []


# ─── O envio avulso ──────────────────────────────────────────────────────────

AVULSOS = [
    pytest.param("/api/shorts/s1/publicar/tiktok/assistido", ("short", "s1", "tiktok"), id="short"),
    pytest.param(
        "/api/shorts/corte/c1/publicar/tiktok-horizontal/assistido",
        ("corte", "c1", "tiktok_horizontal"),
        id="corte",
    ),
]
avulsos = pytest.mark.parametrize(("rota", "envio"), AVULSOS)


@pytest.fixture
def com_pacote(app, monkeypatch):
    """Antes do robô, o avulso monta o pacote do TikTok: o destino de verdade."""
    from app.services.destinos_shorts import DestinoManual

    for rede in (Plataforma.TIKTOK, Plataforma.TIKTOK_HORIZONTAL):
        monkeypatch.setitem(destinos._REGISTRO, rede, DestinoManual(rede))
    return app


@pytest.mark.asyncio
@avulsos
async def test_avulso_que_nao_abre_tenta_de_novo_e_publica(com_pacote, rota, envio):
    app = com_pacote
    await app.dar_capa()
    app.chrome.nao_abre(vezes=1)

    resposta = app.cliente.post(rota, json={"publicar_sozinho": True})

    assert resposta.status_code == 200, resposta.text
    assert len(app.chrome.uploads) == 1
    assert await gravados(app) == [(*envio, "navegador", True)]


@pytest.mark.asyncio
@avulsos
async def test_avulso_que_falha_fica_gravado_e_nao_repete_depois_do_upload(com_pacote, rota, envio):
    app = com_pacote
    await app.dar_capa()
    app.chrome.falhas_do_roteiro = [
        tiktok_studio.RoteiroInterrompido(tiktok_studio.Passo.LEGENDA, "Timeout")
    ]

    resposta = app.cliente.post(rota, json={})

    assert resposta.status_code == 422
    assert resposta.json()["detail"]["passo"] == "legenda"
    assert len(app.chrome.uploads) == 1
    assert await gravados(app) == [(*envio, "pagina_mudou", False)]


@pytest.mark.asyncio
async def test_avulso_sem_conexao_diz_que_o_navegador_nao_abriu(com_pacote):
    """Subia como erro interno, sem dizer o que houve."""
    app = com_pacote
    await app.dar_capa()
    app.chrome.falhas_ao_conectar = [RuntimeError("ECONNREFUSED"), RuntimeError("ECONNREFUSED")]

    resposta = app.cliente.post(AVULSOS[0].values[0], json={})

    assert "Não abri o navegador do robô" in resposta.json()["detail"]
    assert await gravados(app) == [("short", "s1", "tiktok", "navegador", False)]


@pytest.mark.asyncio
async def test_avulso_que_para_no_publicar_nao_conta_como_erro(com_pacote, monkeypatch):
    app = com_pacote
    await app.dar_capa()
    monkeypatch.setattr(publicacao_no_tiktok, "vigiar_publicacao", lambda *_a: None)
    app.chrome.falhas_do_roteiro = [
        tiktok_studio.RoteiroInterrompido(tiktok_studio.Passo.PUBLICAR, "sem confirmação")
    ]

    resposta = app.cliente.post(AVULSOS[0].values[0], json={})

    assert resposta.status_code == 422
    assert await gravados(app) == []


@pytest.mark.asyncio
async def test_avulso_do_instagram_pela_api_conta_como_api(app, monkeypatch):
    _recusar(monkeypatch, Plataforma.INSTAGRAM_REELS)

    app.cliente.post("/api/shorts/s1/publicar/instagram_reels")

    assert await gravados(app) == [("short", "s1", "instagram_reels", "api", False)]


@pytest.mark.asyncio
async def test_montar_a_pasta_do_pacote_nao_e_envio(app, monkeypatch):
    _recusar(monkeypatch, Plataforma.TIKTOK, OSError("disco cheio"))
    destinos._REGISTRO[Plataforma.TIKTOK].modo = ModoPublicacao.MANUAL
    await app.dar_capa()

    app.cliente.post("/api/shorts/s1/publicar/tiktok")

    assert await gravados(app) == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("alvo", "rede"),
    [
        (("short", "s1"), Plataforma.TIKTOK),
        (("corte", "c1"), Plataforma.TIKTOK_HORIZONTAL),
        (("short", "s1"), Plataforma.INSTAGRAM_REELS),
    ],
)
async def test_no_lote_manual_a_pasta_que_falha_nao_e_erro_do_robo(app, monkeypatch, alvo, rede):
    """Nenhum robô rodou: nem conta na hora, nem volta depois como erro antigo."""
    _recusar(monkeypatch, rede, OSError("disco cheio"))
    destinos._REGISTRO[rede].modo = ModoPublicacao.MANUAL
    monkeypatch.setattr(erros_do_robo, "_agora", datetime.utcnow)
    await app.dar_capa()

    lote = await app.rodar_lote([alvo], [rede])

    assert lote.itens[0].estado is EstadoItem.ERRO
    assert await gravados(app) == []
    assert ler(app)["recentes"] == []


@pytest.mark.asyncio
async def test_nao_conseguir_gravar_o_erro_nao_derruba_o_envio(com_pacote, monkeypatch):
    app = com_pacote
    await app.dar_capa()
    app.chrome.nao_abre(vezes=1)

    def banco_travado(*_a, **_k):
        raise RuntimeError("database is locked")

    monkeypatch.setattr(erros_do_robo, "anotar", banco_travado)

    resposta = app.cliente.post(AVULSOS[0].values[0], json={"publicar_sozinho": True})

    assert resposta.status_code == 200


# ─── A contagem que a tela lê ────────────────────────────────────────────────


async def semear(app, *linhas) -> None:
    async with app.fabrica() as db, db.begin():
        db.add_all(linhas)


def erro_em(quando: datetime, categoria="pagina_mudou", **campos) -> ErroDoRobo:
    padrao = {
        "id": f"{categoria}-{quando.isoformat()}",
        "alvo_tipo": "short",
        "alvo_id": "s1",
        "plataforma": "tiktok",
        "categoria": categoria,
        "mensagem": "Timeout",
        "ocorrido_em": quando,
    }
    return ErroDoRobo(**(padrao | campos))


@pytest.mark.asyncio
async def test_o_erro_do_lote_chega_a_tela_na_semana_certa_com_o_nome_do_video(app):
    app.chrome.falhas_do_roteiro = [
        tiktok_studio.RoteiroInterrompido(tiktok_studio.Passo.SESSAO, "sem login")
    ]
    item = await rodar(app, ("short", "s1"), Plataforma.TIKTOK)

    lido = ler(app)

    assert len(lido["semanas"]) == 8
    assert lido["semanas"][0] == {
        "inicio": "2026-12-21",
        "fim": "2026-12-27",
        "por_categoria": {
            "pagina_mudou": 0,
            "navegador": 0,
            "login": 1,
            "api": 0,
            "outro": 0,
            "sem_categoria": 0,
        },
        "total": 1,
        "resolvidos_sozinhos": 0,
    }
    assert lido["recentes"] == [
        {
            "ocorrido_em": "2026-12-22T09:00",
            "alvo_id": "s1",
            "plataforma_rotulo": "TikTok",
            "rotulo": "Trecho 1",
            "categoria": "login",
            "mensagem": item.detalhe,
            "resolvido_sozinho": False,
        }
    ]


@pytest.mark.asyncio
async def test_a_semana_e_a_do_operador_e_nao_a_do_utc(app):
    # 00:30 de segunda em UTC ainda é domingo, 21:30, em Brasília.
    await semear(app, erro_em(datetime(2026, 12, 21, 0, 30)))

    assert [s["total"] for s in ler(app)["semanas"][:2]] == [0, 1]


@pytest.mark.asyncio
async def test_o_primeiro_dia_da_janela_entra_e_o_anterior_nao(app):
    await semear(
        app,
        erro_em(datetime(2026, 11, 2, 3, 0)),  # segunda, 00:00 em Brasília
        erro_em(datetime(2026, 11, 2, 2, 59), "login"),  # domingo, 23:59
    )

    ultima = ler(app)["semanas"][-1]

    assert (ultima["inicio"], ultima["total"]) == ("2026-11-02", 1)


@pytest.mark.asyncio
async def test_a_primeira_semana_vem_inteira_a_leste_de_greenwich(app, monkeypatch):
    toquio = timezone(timedelta(hours=9))
    monkeypatch.setattr(
        erros_do_robo, "_no_fuso_local", lambda q: q.replace(tzinfo=UTC).astimezone(toquio)
    )
    await semear(app, erro_em(datetime(2026, 11, 1, 16, 0)))  # segunda, 01:00 em Tóquio

    assert ler(app)["semanas"][-1]["total"] == 1


@pytest.mark.asyncio
async def test_o_erro_antigo_aparece_sem_categoria_com_a_mensagem_limpa(app):
    antigo = {"alvo_id": "s1", "estado": "erro", "atualizado_em": datetime(2026, 12, 15, 12, 0)}
    await semear(
        app,
        PublicacaoShort(
            id="a", plataforma="tiktok", detalhe=r"parou em C:\Users\Ana\v.mp4", **antigo
        ),
        # Não são erro do robô: o YouTube e o que não terminou em erro.
        PublicacaoShort(id="b", plataforma="youtube_shorts", **antigo),
        PublicacaoShort(id="c", plataforma="tiktok", **{**antigo, "estado": "publicado"}),
    )

    lido = ler(app)

    assert lido["semanas"][1]["por_categoria"]["sem_categoria"] == 1
    assert [(e["categoria"], e["mensagem"]) for e in lido["recentes"]] == [
        ("sem_categoria", "parou em v.mp4")
    ]


@pytest.mark.asyncio
async def test_o_erro_novo_nao_conta_de_novo_como_antigo(app):
    quando = datetime(2026, 12, 22, 11, 0)
    await semear(
        app,
        PublicacaoShort(
            id="r1",
            alvo_id="s1",
            plataforma="tiktok",
            estado="erro",
            modo="assistido",
            atualizado_em=quando,
        ),
        erro_em(quando, publicacao_id="r1"),
    )

    lido = ler(app)

    assert [e["categoria"] for e in lido["recentes"]] == ["pagina_mudou"]
    assert lido["semanas"][0]["total"] == 1


@pytest.mark.asyncio
async def test_o_publiquei_depois_do_erro_nao_apaga_o_erro_da_conta(app):
    """O registro do envio muda para publicado; o erro continua tendo acontecido."""
    app.chrome.nao_abre(vezes=2)
    await rodar(app, ("short", "s1"), Plataforma.TIKTOK)

    await publicacao_lote.confirmar("s1", Plataforma.TIKTOK)

    assert ler(app)["semanas"][0]["por_categoria"]["navegador"] == 1


@pytest.mark.asyncio
async def test_a_conta_sai_do_banco_e_sobrevive_ao_reinicio(app, monkeypatch):
    app.chrome.nao_abre(vezes=2)
    await rodar(app, ("short", "s1"), Plataforma.TIKTOK)
    antes = ler(app)

    monkeypatch.setattr(publicacao_lote, "_lote_atual", None)

    assert ler(app) == antes


@pytest.mark.asyncio
async def test_os_recentes_vem_do_mais_novo_e_param_em_cinquenta(app):
    inicio = datetime(2026, 12, 21, 12, 0)
    await semear(app, *[erro_em(inicio + timedelta(minutes=n), mensagem=str(n)) for n in range(51)])

    lido = ler(app)

    assert [e["mensagem"] for e in lido["recentes"]] == [str(n) for n in range(50, 0, -1)]
    assert lido["semanas"][0]["total"] == 51


@pytest.mark.asyncio
async def test_video_apagado_do_app_ainda_conta_sem_nome(app):
    await semear(app, erro_em(datetime(2026, 12, 21, 12, 0), alvo_id="sumiu"))

    assert [e["rotulo"] for e in ler(app)["recentes"]] == [""]


def test_o_envio_de_antes_da_coluna_do_modo_continua_erro_antigo(tmp_path, monkeypatch):
    """O boot cria a coluna vazia, e é o vazio que a leitura toma por "de antes"."""
    db = tmp_path / "antigo.db"
    _banco_antigo(db)
    with sqlite3.connect(db) as c:
        c.execute("ALTER TABLE publicacoes_shorts DROP COLUMN modo")
        c.execute(
            "INSERT INTO publicacoes_shorts (id, alvo_tipo, alvo_id, plataforma, estado, lote_id,"
            " url, detalhe, criado_em, atualizado_em) VALUES ('velho', 'short', 's1', 'tiktok',"
            " 'erro', '', '', '', '2026-12-01', '2026-12-01')"
        )

    _boot(db, monkeypatch)

    with sqlite3.connect(db) as c:
        assert c.execute("SELECT id, modo FROM publicacoes_shorts").fetchall() == [("velho", "")]
