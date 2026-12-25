"""RN-61: colar a URL basta. A live termina com os cortes das duas IAs e os trechos.

O pedido do Paulo: "depois de baixar o vídeo e a transcrição, seja feita a análise pelo
Claude e Gemini, direto, sem eu precisar apertar botão. E depois executar a geração dos
trechos". Cada teste cria a live pela API e não chama mais nada: nenhum navegador aberto.
"""

import shutil

import pytest
import pytest_asyncio
from app.models import StatusProjeto
from app.services import cadeia_da_analise, encerramento, tasks

from tests.services.cadeia_de_mentira import (
    Banco,
    IasDeMentira,
    cliente,
    criar_live,
    esperar,
    esperar_o_fundo,
    ligar_o_youtube,
    subir_o_backend,
)


@pytest.fixture
def ias(monkeypatch) -> IasDeMentira:
    de_mentira = IasDeMentira()
    de_mentira.ligar(monkeypatch)
    yield de_mentira
    de_mentira.soltar.set()


@pytest_asyncio.fixture
async def banco(tmp_path, monkeypatch):
    aberto = Banco(tmp_path / "projetos.db", monkeypatch)
    await aberto.abrir()
    yield aberto
    await aberto.fechar()


async def _situacao(http, projeto_id: str) -> dict:
    resposta = await http.get(f"/api/projetos/{projeto_id}/cadeia")
    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    return {**corpo, "etapas": {e["etapa"]: e for e in corpo["etapas"]}}


def _situacoes(situacao: dict) -> list[str]:
    return [e["situacao"] for e in situacao["etapas"].values()]


async def _conferir_live_completa(banco, projeto_id: str) -> None:
    projeto = await banco.projeto(projeto_id)
    assert (projeto.status, projeto.erro_msg or "") == (StatusProjeto.ANALISADO, "")
    cortes = await banco.cortes(projeto_id)
    assert {t: c["ias"] for t, c in cortes.items()} == {
        "CORTE-A": "claude+gemini",
        "CORTE-B": "claude",
        "CORTE-C": "gemini",
    }
    for titulo, corte in cortes.items():
        assert corte["desvios"], f"{titulo} ficou sem trechos a remover"
        assert corte["geracoes"] == 1, f"{titulo} teve {corte['geracoes']} rodadas de trechos"


@pytest.mark.asyncio
@pytest.mark.parametrize("com_legenda", [True, False], ids=["com-legenda", "sem-legenda"])
async def test_colar_a_url_basta(banco, ias, monkeypatch, com_legenda):
    """Sem legenda no YouTube, a live é transcrita no computador (RN-49) e segue igual."""
    ligar_o_youtube(monkeypatch, com_legenda=com_legenda)
    async with cliente() as http:
        projeto_id = await criar_live(http)
        await esperar_o_fundo()

    await _conferir_live_completa(banco, projeto_id)
    # Uma análise por IA, e os trechos só depois das duas, uma vez por corte.
    assert [etapa for _, etapa in ias.chamadas[:2]] == ["analise", "analise"]
    assert ias.analises() == ["claude", "gemini"]
    assert ias.trechos() == [("claude", "CORTE-A"), ("claude", "CORTE-B"), ("gemini", "CORTE-C")]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("quebrada", "outra", "cortes_da_outra"),
    [("claude", "gemini", ["CORTE-A2", "CORTE-C"]), ("gemini", "claude", ["CORTE-A", "CORTE-B"])],
)
async def test_uma_ia_que_falha_nao_impede_a_outra(
    banco, ias, monkeypatch, quebrada, outra, cortes_da_outra
):
    ligar_o_youtube(monkeypatch)
    ias.quebradas[quebrada] = "Sessão vencida: faça login de novo."
    async with cliente() as http:
        projeto_id = await criar_live(http)
        await esperar_o_fundo()

        cortes = await banco.cortes(projeto_id)
        assert list(cortes) == cortes_da_outra
        assert all(c["desvios"] for c in cortes.values())

        situacao = await _situacao(http, projeto_id)
        assert situacao["etapas"][quebrada]["situacao"] == "falhou"
        assert "faça login" in situacao["etapas"][quebrada]["motivo"]
        assert situacao["etapas"][outra]["situacao"] == "feita"
        assert situacao["pode_repetir"] is True

        # Repetir roda só a que faltou.
        ias.quebradas.clear()
        ias.chamadas.clear()
        resposta = await http.post(f"/api/projetos/{projeto_id}/cadeia/repetir")
        assert resposta.status_code == 202, resposta.text
        await esperar_o_fundo()

        assert ias.analises() == [quebrada]
        cortes = await banco.cortes(projeto_id)
        assert len(cortes) == 3
        assert all(c["desvios"] for c in cortes.values())
        situacao = await _situacao(http, projeto_id)
        assert _situacoes(situacao) == ["feita", "feita", "feita"]
        assert situacao["pode_repetir"] is False


@pytest.mark.asyncio
async def test_as_duas_falhando_a_live_vai_para_erro_com_o_motivo_e_reiniciar_continua(
    banco, ias, monkeypatch
):
    ligar_o_youtube(monkeypatch)
    ias.quebradas = {"claude": "login do Claude venceu", "gemini": "login do Gemini venceu"}
    async with cliente() as http:
        projeto_id = await criar_live(http)
        await esperar_o_fundo()

        projeto = await banco.projeto(projeto_id)
        assert projeto.status == StatusProjeto.ERRO
        assert "Claude: login do Claude venceu" in projeto.erro_msg
        assert "Gemini: login do Gemini venceu" in projeto.erro_msg

        ias.quebradas = {}
        resposta = await http.post(f"/api/projetos/{projeto_id}/reiniciar")
        assert resposta.status_code == 200, resposta.text
        assert resposta.json()["etapa"] == "analisar"
        await esperar_o_fundo()

    await _conferir_live_completa(banco, projeto_id)


@pytest.mark.asyncio
@pytest.mark.parametrize("queda", ["fechado", "derrubado"])
async def test_backend_reiniciado_entre_as_duas_ias_continua_de_onde_parou(
    banco, ias, monkeypatch, tmp_path, queda
):
    """`derrubado` é a queda de energia: sobra o que estava no disco naquele instante."""
    ligar_o_youtube(monkeypatch)
    ias.segurar = ("gemini", "analise")
    async with cliente() as http:
        projeto_id = await criar_live(http)
        await esperar(lambda: ias.chamadas[-1:] == [("gemini", "analise")])
        assert (await banco.projeto(projeto_id)).status == StatusProjeto.ANALISANDO

        no_disco = tmp_path / "no-instante-da-queda.db"
        shutil.copy(banco.arquivo, no_disco)
        ias.soltar.set()
        await encerramento.encerrar_com_calma()
        assert not tasks._background_tasks
        if queda == "derrubado":
            banco.arquivo = no_disco
            await banco.abrir()

        ias.segurar = None
        ias.chamadas.clear()
        assert await subir_o_backend() == [projeto_id]
        await esperar_o_fundo()

        assert ias.analises() == ["gemini"], "a IA que já respondeu não roda de novo"
        await _conferir_live_completa(banco, projeto_id)
        assert _situacoes(await _situacao(http, projeto_id)) == ["feita", "feita", "feita"]


@pytest.mark.asyncio
async def test_varias_lives_coladas_juntas_sao_analisadas_uma_por_vez(banco, ias, monkeypatch):
    ligar_o_youtube(monkeypatch)
    ias.segurar = ("claude", "analise")
    async with cliente() as http:
        lives = [await criar_live(http, video) for video in ("aaaaaaaaaaa", "bbbbbbbbbbb")]
        lives.append(await criar_live(http, "ccccccccccc"))
        await esperar(lambda: all(cadeia_da_analise.andamento(live) for live in lives))
        await esperar(lambda: ias.analises() == ["claude"])
        situacoes = [await _situacao(http, live) for live in lives]
        assert all(s["em_curso"] for s in situacoes)
        assert sorted(s["aguardando_a_vez"] for s in situacoes) == [False, True, True]
        ias.soltar.set()
        await esperar_o_fundo()

    for live in lives:
        await _conferir_live_completa(banco, live)
    assert ias.analises() == ["claude", "gemini"] * 3, "a análise de uma live não entra na da outra"
