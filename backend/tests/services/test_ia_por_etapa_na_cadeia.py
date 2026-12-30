"""RN-89 na análise automática da live (RN-61), no ranking e nas novidades: a API, o banco e
a fila de verdade; só os CLIs das IAs são de mentira."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
import pytest_asyncio
from app import database
from app.domain.projeto import cadeia_da_analise as dominio
from app.domain.projeto.cadeia_da_analise import Cadeia, PlanoDaCadeia
from app.infrastructure import (
    antigravity_cli_client,
    causa_da_falha,
    claude_cli_client,
    disjuntor_ia,
)
from app.models import Corte, CorteSnapshot, Projeto, StatusProjeto
from app.services import novidades, sentimento_do_ranking
from app.services.analise import AnaliseService
from app.services.canal import ia_por_etapa
from sqlalchemy import select

from tests.services.cadeia_de_mentira import (
    Banco,
    IasDeMentira,
    cliente,
    criar_live,
    esperar,
    esperar_o_fundo,
    falas,
    ligar_o_youtube,
    subir_o_backend,
)


@pytest.fixture
def ias(tmp_path, monkeypatch) -> IasDeMentira:
    canal = tmp_path / "canal-teste"
    canal.mkdir()
    # Só esta configuração mora na pasta do teste: o resto do canal é o do conftest.
    monkeypatch.setattr(
        ia_por_etapa, "_db_e_canal", lambda *_a: (tmp_path / "settings.db", canal.name)
    )
    de_mentira = IasDeMentira()
    de_mentira.ligar(monkeypatch)
    ligar_o_youtube(monkeypatch)
    yield de_mentira
    de_mentira.soltar.set()


@pytest_asyncio.fixture
async def banco(tmp_path, monkeypatch):
    aberto = Banco(tmp_path / "projetos.db", monkeypatch)
    await aberto.abrir()
    yield aberto
    await aberto.fechar()


async def _colar_a_url() -> tuple[str, dict]:
    async with cliente() as http:
        live = await criar_live(http)
        await esperar_o_fundo()
        return live, (await http.get(f"/api/projetos/{live}/cadeia")).json()


@pytest.mark.asyncio
@pytest.mark.parametrize("ia", ["claude", "gemini"])
async def test_so_com_uma_ia_a_outra_nao_e_chamada(banco, ias, ia):
    ia_por_etapa.definir({"analise": ia, "assuntos": ia})

    live, cadeia = await _colar_a_url()

    assert {quem for quem, _etapa in ias.chamadas} == {ia}
    assert ias.mapas == [ia]
    assert [e["etapa"] for e in cadeia["etapas"]] == [ia, "trechos"]
    assert {e["situacao"] for e in cadeia["etapas"]} == {"feita"}
    assert not cadeia["pode_repetir"], "a IA que não foi pedida não é pendência"
    assert {c["ias"] for c in (await banco.cortes(live)).values()} == {ia}


@pytest.mark.asyncio
async def test_os_trechos_seguem_a_escolha_deles_e_nao_a_da_analise(banco, ias):
    ia_por_etapa.definir({"trechos": "gemini"})

    await _colar_a_url()

    assert ias.analises() == ["claude", "gemini"]
    assert [ia for ia, _corte in ias.trechos()] == ["gemini"] * 3


@pytest.mark.asyncio
async def test_se_a_escolhida_dos_assuntos_falha_a_outra_faz_o_mapa(banco, ias, monkeypatch):
    ia_por_etapa.definir({"assuntos": "gemini"})
    responder = ias.responder

    def sem_o_mapa_do_gemini(ia, prompt):
        resposta = responder(ia, prompt)
        if ia == "gemini" and "assuntos" in resposta:
            raise causa_da_falha.ErroDoCli("Sem cota", causa=causa_da_falha.SEM_LOGIN)
        return resposta

    monkeypatch.setattr(ias, "responder", sem_o_mapa_do_gemini)

    _live, cadeia = await _colar_a_url()

    assert ias.mapas == ["gemini", "claude"]
    assert not cadeia["pode_repetir"], "o mapa saiu"


@pytest.mark.asyncio
async def test_mudar_a_escolha_no_meio_nao_muda_a_live_em_andamento(banco, ias):
    ias.segurar = ("claude", "analise")
    async with cliente() as http:
        live = await criar_live(http)
        await esperar(lambda: ias.chamadas)
        ia_por_etapa.definir({"analise": "claude", "trechos": "gemini", "assuntos": "gemini"})
        ias.soltar.set()
        await esperar_o_fundo()

    assert ias.analises() == ["claude", "gemini"], "terminou com as duas"
    assert ("claude", "CORTE-B") in ias.trechos(), "os trechos são de quem propôs"
    assert ias.mapas == ["claude"]
    assert len(await banco.cortes(live)) == 3


@pytest.mark.asyncio
async def test_a_live_retomada_no_boot_termina_com_o_que_comecou(banco, ias):
    """O plano vai gravado na live: o backend que sobe com outra escolha não o troca."""
    plano = PlanoDaCadeia(analise=("gemini",), trechos="gemini", assuntos=("gemini",))
    await banco.gravar(
        Projeto(
            id="live",
            youtube_url="https://www.youtube.com/watch?v=pVpYFXQS5Gk",
            status=StatusProjeto.PRONTO,
            transcricao_raw=json.dumps(falas()),
            duracao_segundos=900,
            cadeia_da_analise=dominio.gravar(dominio.nova_cadeia(plano)),
        )
    )
    ia_por_etapa.definir({"analise": "claude", "trechos": "claude"})

    await subir_o_backend()
    await esperar_o_fundo()

    assert {ia for ia, _etapa in ias.chamadas} == {"gemini"}


def test_a_cadeia_gravada_antes_desta_escolha_segue_com_as_duas():
    antiga = json.loads(dominio.gravar(Cadeia(faltam=["gemini"])))
    del antiga["plano"]

    lida = dominio.ler(json.dumps(antiga))

    assert lida is not None
    assert lida.plano == PlanoDaCadeia()
    assert lida.a_analisar == ["gemini"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("pergunta", "analisaram", "disse"),
    [("", ["gemini"], "com o Gemini."), ("?as_duas=true", ["claude", "gemini"], "Claude e o Gem")],
)
async def test_o_botao_da_live_usa_a_escolha_e_as_duas_continua_a_um_clique(
    banco, ias, pergunta, analisaram, disse
):
    ia_por_etapa.definir({"analise": "gemini"})
    await banco.gravar(
        Projeto(
            id="live",
            youtube_url="https://www.youtube.com/watch?v=pVpYFXQS5Gk",
            status=StatusProjeto.PRONTO,
            transcricao_raw=json.dumps(falas()),
            duracao_segundos=900,
        )
    )
    async with cliente() as http:
        resposta = await http.post(f"/api/projetos/live/cadeia{pergunta}")
        await esperar_o_fundo()

    assert ias.analises() == analisaram
    assert disse in resposta.json()["message"]


@pytest.mark.asyncio
async def test_a_analise_de_um_intervalo_usa_a_ia_da_etapa_e_grava_quem_propos(banco, ias):
    ia_por_etapa.definir({"analise": "gemini"})
    await banco.gravar(
        Projeto(
            id="live",
            youtube_url="https://www.youtube.com/watch?v=pVpYFXQS5Gk",
            status=StatusProjeto.ANALISADO,
            transcricao_raw=json.dumps(falas()),
            duracao_segundos=900,
        )
    )

    await AnaliseService.analisar_intervalo("live", 0, 800)

    assert ias.analises() == ["gemini"]
    async with database.AsyncSessionLocal() as db:
        origens = set(await db.scalars(select(CorteSnapshot.origem_analise)))
    assert origens == {"gemini"}


@pytest.mark.asyncio
async def test_a_rota_sem_provider_usa_a_da_etapa_e_diz_quem_respondeu(banco, ias):
    ia_por_etapa.definir({"trechos": "gemini"})
    live, _cadeia = await _colar_a_url()
    async with database.AsyncSessionLocal() as db:
        corte_id = await db.scalar(select(Corte.id).where(Corte.projeto_id == live))
    ias.chamadas.clear()

    async with cliente() as http:
        padrao = await http.post(f"/api/claude/corte/{corte_id}/gerar-trechos")
        outra = await http.post(f"/api/claude/corte/{corte_id}/gerar-trechos?provider=claude")

    assert [padrao.json()["provider"], outra.json()["provider"]] == ["gemini", "claude"]
    assert [ia for ia, _corte in ias.chamadas] == ["gemini", "claude"]


# ─── o ranking e as novidades, que só conheciam o Claude ──────────────────────


@pytest.fixture
def so_o_gemini(ias, monkeypatch) -> list[dict]:
    """O Gemini anota o pedido; chamar o Claude reprova."""
    pedidos: list[dict] = []

    async def gemini(prompt, **opcoes):
        pedidos.append(opcoes)
        return {"score": 8, "destaques": ["bom"]}

    async def claude(*_a, **_k):
        raise AssertionError("chamou o Claude")

    monkeypatch.setattr(antigravity_cli_client, "generate_json", gemini)
    monkeypatch.setattr(claude_cli_client, "generate_json", claude)
    return pedidos


_COMENTARIO = SimpleNamespace(texto="gostei muito", likes=3)


@pytest.mark.asyncio
async def test_o_sentimento_do_ranking_sai_pelo_gemini_e_cede_a_vez(so_o_gemini):
    ia_por_etapa.definir({"sentimento": "gemini"})

    nota = await sentimento_do_ranking.avaliar_sentimento_dos_comentarios([_COMENTARIO])

    assert nota == (8.0, ["bom"])
    contexto = so_o_gemini[0]["contexto"]
    assert (contexto.etapa, contexto.background) == ("sentimento-ranking", True)


@pytest.mark.asyncio
async def test_com_a_ia_suspensa_o_ranking_para_em_vez_de_perder_a_nota(ias, monkeypatch):
    """O Gemini não avisa que o limite acabou: quem para o lote é a suspensão (RN-52)."""
    ia_por_etapa.definir({"sentimento": "gemini"})

    async def suspensa(*_a, **_k):
        raise disjuntor_ia.IaSuspensa("Gemini suspenso")

    monkeypatch.setattr(antigravity_cli_client, "generate_json", suspensa)

    with pytest.raises(disjuntor_ia.IaSuspensa):
        await sentimento_do_ranking.avaliar_sentimento_dos_comentarios([_COMENTARIO])


@pytest.mark.asyncio
async def test_as_novidades_sao_traduzidas_pelo_gemini(ias, tmp_path, monkeypatch):
    ia_por_etapa.definir({"novidades": "gemini"})
    (tmp_path / "changelog.d").mkdir()
    (tmp_path / "CHANGELOG.md").write_text(
        "# Changelog\n\n## [0.6.0] - 2026-10-07\n\n### Added\n- **Covers.** x (D-909).\n", "utf-8"
    )
    monkeypatch.setattr(novidades.channel_paths, "repo_root", lambda: tmp_path)
    monkeypatch.setattr(
        novidades.channel_paths, "settings_db_path", lambda: tmp_path / "settings.db"
    )
    chave = novidades.listar()[0].novidades[0].entrada.chave

    async def gemini(_prompt, **_opcoes):
        return {"traducoes": [{"chave": chave, "titulo": "Capas", "resumo": "x", "como_usar": "y"}]}

    monkeypatch.setattr(antigravity_cli_client, "generate_json", gemini)

    assert await novidades.traduzir("0.6.0") == (1, 0)
