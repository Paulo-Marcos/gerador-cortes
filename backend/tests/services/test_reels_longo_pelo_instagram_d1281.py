"""D-1281: Reels de 90s ou mais vai pelo instagram.com, na hora (RN-46).

O criador de Reels do Meta Business Suite agenda, mas recusa vídeo longo
("trim the video to be less than 90 seconds", caso real de 222s). O compositor
do instagram.com aceita e não agenda. Então o longo larga a data e sai na hora,
e o curto segue agendando como antes.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from app.domain.publicacao import business_suite_reels as regra
from app.domain.publicacao.agendamento import Agendamento
from app.domain.publicacao.instagram_reels import aba_ja_cumpriu
from app.domain.publicacao.publicacao import MetadadosBase, Plataforma
from app.domain.publicacao.ritmo_publicacao import EstadoItem
from app.models import PublicacaoShort, Short
from app.services import business_suite_reels, destinos_assistidos, instagram_reels
from app.services import publicacao_lote as lote_svc
from app.services.publicacao_destinos import ContextoPublicacao

from tests.services.test_publicacao_lote_d564 import _rodar, ambiente  # noqa: F401

QUANDO = Agendamento.de_texto("2030-01-10T19:00")
MARCA = "cortadorlive-abc123"


def _contexto(duracao_seg: float) -> ContextoPublicacao:
    return ContextoPublicacao(
        short_id="s1",
        arquivo=Path("reel.mp4"),
        duracao_seg=duracao_seg,
        vertical=True,
        base=MetadadosBase(titulo="Um titulo", descricao="", hashtags=[]),
    )


# ── a regra ─────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("duracao", "aceita"), [(40.0, True), (89.99, True), (90.0, False), (222.2, False)]
)
def test_o_business_suite_aceita_so_reels_com_menos_de_90s(duracao, aceita):
    """'less than 90 seconds', na mensagem da Meta: 90 cravado também fica de fora."""
    assert regra.aceita_a_duracao(duracao) is aceita


def test_o_motivo_diz_a_duracao_e_que_sai_na_hora():
    motivo = regra.motivo_de_sair_na_hora(222.2)

    assert "222" in motivo
    assert "90s" in motivo
    assert "na hora" in motivo


# ── o destino ───────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_longo_com_data_larga_a_data_e_vai_pelo_instagram_com():
    destino = destinos_assistidos.DestinoInstagramReelsAssistido(agendamento=QUANDO)

    await destino.preparar(_contexto(222.2))

    assert destino.agendamento is None
    assert destino._robo() is instagram_reels
    assert "222" in destino.na_hora_porque


@pytest.mark.asyncio
async def test_curto_com_data_continua_agendando_pelo_business_suite():
    destino = destinos_assistidos.DestinoInstagramReelsAssistido(agendamento=QUANDO)

    await destino.preparar(_contexto(60.0))

    assert destino.agendamento == QUANDO
    assert destino._robo() is business_suite_reels
    assert destino.na_hora_porque == ""


@pytest.mark.asyncio
async def test_longo_sem_data_nao_ganha_motivo():
    """Sem data não há o que largar: é o instagram.com de sempre, sem recado novo."""
    destino = destinos_assistidos.DestinoInstagramReelsAssistido()

    await destino.preparar(_contexto(222.2))

    assert destino._robo() is instagram_reels
    assert destino.na_hora_porque == ""


@pytest.mark.asyncio
async def test_o_longo_sobe_sem_data_e_o_relatorio_traz_o_motivo(monkeypatch):
    recebido: dict = {}

    async def subir(**kwargs):
        recebido.update(kwargs)
        return {"passos": [], "resumo": "ok", "avisos": ["capa ok"], "publicado": False}

    monkeypatch.setattr(instagram_reels, "subir_assistido", subir)
    destino = destinos_assistidos.DestinoInstagramReelsAssistido(agendamento=QUANDO)
    await destino.preparar(_contexto(222.2))

    relatorio = await destino._subir({"video": "reel.mp4", "titulo": "t"}, MARCA, False)

    assert "agendamento" not in recebido
    assert relatorio["avisos"] == [destino.na_hora_porque, "capa ok"]


# ── a faxina das abas ───────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("url", "nome", "compositor_aberto", "cumpriu"),
    [
        ("https://www.instagram.com/", MARCA, False, True),
        ("https://www.instagram.com/", MARCA, True, False),
        ("https://www.instagram.com/", "", False, False),
        ("https://business.facebook.com/latest/reels_composer", MARCA, False, False),
    ],
)
def test_so_a_aba_marcada_do_instagram_com_sem_compositor_ja_cumpriu(
    url, nome, compositor_aberto, cumpriu
):
    """A sem marca é a de login ou a do operador; com o compositor aberto, ainda espera."""
    assert aba_ja_cumpriu(url, nome, compositor_aberto) is cumpriu


@pytest.mark.asyncio
async def test_a_faxina_tambem_fecha_a_aba_publicada_do_instagram_com(monkeypatch):
    class Aba:
        def __init__(self, url, nome, compositor_aberto):
            self.url = url
            self.nome = nome
            self.compositor_aberto = compositor_aberto

    def pagina_do_playwright(aba, *_args, **_kwargs):
        return SimpleNamespace(
            nome_da_janela=lambda: aba.nome,
            existe=lambda alvo, **_: alvo == "dialogo" and aba.compositor_aberto,
        )

    perguntas = {}

    def fechar(perfil, fica):
        perguntas["publicada"] = fica(Aba("https://www.instagram.com/", MARCA, False))
        perguntas["esperando"] = fica(Aba("https://www.instagram.com/", MARCA, True))
        perguntas["login"] = fica(Aba("https://www.instagram.com/", "", False))
        perguntas["agendada"] = fica(
            Aba("https://business.facebook.com/latest/posts/scheduled_posts", MARCA, False)
        )
        return 2

    monkeypatch.setattr(destinos_assistidos, "PaginaDoPlaywright", pagina_do_playwright)
    monkeypatch.setattr(destinos_assistidos.abas_do_robo, "fechar_abas_que_sobraram", fechar)
    monkeypatch.setattr(instagram_reels, "perfil_do_chrome", lambda: Path("perfil"))

    assert await destinos_assistidos.DestinoInstagramReelsAssistido.fechar_abas() == 2
    assert perguntas == {
        "publicada": False,
        "esperando": True,
        "login": True,
        "agendada": False,
    }


# ── o lote ──────────────────────────────────────────────────────────────────


@pytest.fixture
def robos(monkeypatch):
    """Os dois robôs do Instagram de mentira, anotando quem foi chamado."""
    chamados: list[str] = []

    def falso(nome):
        async def subir(**kwargs):
            chamados.append(nome)
            return {"passos": [], "resumo": "ok", "avisos": [], "publicado": False}

        async def aguardar(*, marca="", segundos=None, parar=None):
            return True

        return subir, aguardar

    for modulo, nome in ((instagram_reels, "instagram.com"), (business_suite_reels, "suite")):
        subir, aguardar = falso(nome)
        monkeypatch.setattr(modulo, "subir_assistido", subir)
        monkeypatch.setattr(modulo, "aguardar_publicacao", aguardar)
    return chamados


async def _alongar(factory, short_id: str, segundos: float) -> None:
    async with factory() as db:
        short = await db.get(Short, short_id)
        short.fim_seg = short.inicio_seg + segundos
        await db.commit()


async def _agendado_no_banco(factory, registro_id: str):
    async with factory() as db:
        return (await db.get(PublicacaoShort, registro_id)).agendado_para


@pytest.mark.asyncio
async def test_no_lote_o_longo_com_data_sai_na_hora_e_diz_isso(ambiente, robos):  # noqa: F811
    factory, raias = ambiente
    await _alongar(factory, "s1", 222.2)
    detalhes: list[tuple[EstadoItem, str]] = []
    original = lote_svc._mudar

    async def espiar(item, estado, **kwargs):
        await original(item, estado, **kwargs)
        detalhes.append((estado, item.detalhe))

    lote_svc._mudar = espiar
    try:
        lote = await lote_svc.criar(
            alvos=[(lote_svc.ALVO_SHORT, "s1")],
            plataformas=[Plataforma.INSTAGRAM_REELS],
            opcoes=lote_svc.OpcoesDoLote(instagram_assistido=True, agendamento=QUANDO),
        )
        await _rodar(raias)
    finally:
        lote_svc._mudar = original

    item = lote.itens[0]
    assert robos == ["instagram.com"]
    assert item.estado is EstadoItem.PUBLICADO
    assert item.detalhe.startswith("publicado na hora no Instagram Reels")
    assert "222" in item.detalhe
    assert item.como_dict()["agendado_para"] == ""
    assert await _agendado_no_banco(factory, item.registro_id) is None
    sua_vez = [d for e, d in detalhes if e is EstadoItem.SUA_VEZ]
    assert len(sua_vez) == 1
    assert "clique em Publicar" in sua_vez[0]
    assert "na hora" in sua_vez[0]


@pytest.mark.asyncio
async def test_no_lote_o_curto_com_data_segue_agendado_no_business_suite(
    ambiente,  # noqa: F811
    robos,
):
    factory, raias = ambiente

    lote = await lote_svc.criar(
        alvos=[(lote_svc.ALVO_SHORT, "s1")],
        plataformas=[Plataforma.INSTAGRAM_REELS],
        opcoes=lote_svc.OpcoesDoLote(instagram_assistido=True, agendamento=QUANDO),
    )
    await _rodar(raias)

    item = lote.itens[0]
    assert robos == ["suite"]
    assert item.detalhe == "publicado no Instagram Reels"
    assert item.como_dict()["agendado_para"] == QUANDO.legivel()
    assert await _agendado_no_banco(factory, item.registro_id) is not None
