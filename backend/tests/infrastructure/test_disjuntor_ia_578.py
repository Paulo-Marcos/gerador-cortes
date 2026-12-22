"""O disjuntor da fila de IA: nenhuma rajada de falhas maior que N (#578, RN-52).

O CLI é trocado por uma função que conta quantas vezes foi chamada: é esse número, e
não o estado interno do disjuntor, que a regra limita.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable

import pytest
from app.config import settings
from app.core.tarefas_ativas import TarefasAtivas
from app.domain.compartilhado.erros import PedidoInvalido
from app.infrastructure import antigravity_cli_client as agy
from app.infrastructure import causa_da_falha, disjuntor_ia, llm_calls_store
from app.infrastructure import claude_cli_client as cli
from app.infrastructure import youtube_data_api as youtube
from app.routers import fila_de_ia as rota
from app.services import depois_da_analise, sentimento_do_ranking, trechos_com_legenda
from app.services.corte import CorteService

N = 3
_PRAZO_S = 5.0


class CliFalso:
    """Conta as execuções e responde o que `decidir(n)` mandar para a n-ésima."""

    def __init__(self) -> None:
        self.execucoes = 0
        self.decidir: Callable[[int], object] = lambda _n: _falha()

    def __call__(self, *_args, **_kwargs) -> dict:
        self.execucoes += 1
        resultado = self.decidir(self.execucoes)
        if isinstance(resultado, Exception):
            raise resultado
        return {"result": resultado, "response": resultado}


def _falha(*, transient: bool = False) -> Exception:
    # Um tipo que os dois clientes tratam como erro do próprio CLI.
    return cli.ClaudeCliError(
        "o CLI caiu", transient=transient, causa=causa_da_falha.CODIGO_DE_SAIDA
    )


@pytest.fixture
def registros(monkeypatch):
    gravados: list[llm_calls_store.LlmCallRecord] = []
    monkeypatch.setattr(llm_calls_store, "gravar_llm_call", gravados.append)
    return gravados


@pytest.fixture
def falso(monkeypatch, registros):
    dublê = CliFalso()
    monkeypatch.setattr(cli, "_run_sync", dublê)
    monkeypatch.setattr(agy, "_run_sync", dublê)
    monkeypatch.setattr(cli, "_backoff", lambda _tentativa: 0.0)
    monkeypatch.setattr(settings, "claude_cli_enabled", True)
    monkeypatch.setattr(settings, "claude_cli_retries", 0)
    monkeypatch.setattr(settings, "agy_cli_retries", 0)
    monkeypatch.setattr(settings, "ia_falhas_seguidas_para_suspender", N)
    return dublê


async def _tentar(modulo=cli, **kwargs) -> str | Exception:
    try:
        return await modulo.generate_text("p", model="m", **kwargs)
    except Exception as exc:  # noqa: BLE001 — o teste olha o erro
        return exc


async def _ate(condicao: Callable[[], bool]) -> None:
    async with asyncio.timeout(_PRAZO_S):
        while not condicao():
            await asyncio.sleep(0.005)


@pytest.mark.asyncio
@pytest.mark.parametrize("modulo", [cli, agy])
@pytest.mark.parametrize("tentativas_extras", [0, 4])
async def test_o_lote_simultaneo_para_na_terceira_falha(
    falso, monkeypatch, modulo, tentativas_extras
):
    """Com novas tentativas, as chamadas se revezam na fila: a rajada segue sendo N."""
    monkeypatch.setattr(settings, "claude_cli_retries", tentativas_extras)
    monkeypatch.setattr(settings, "agy_cli_retries", tentativas_extras)
    falso.decidir = lambda _n: _falha(transient=tentativas_extras > 0)

    erros = await asyncio.gather(*(_tentar(modulo) for _ in range(25)))

    assert falso.execucoes == N
    recusadas = [e for e in erros if isinstance(e, disjuntor_ia.IaSuspensa)]
    assert len(recusadas) == 25 - N


@pytest.mark.asyncio
async def test_a_recusa_diz_o_motivo_e_o_que_fazer(falso):
    for _ in range(N):
        await _tentar()

    recusa = await _tentar()

    assert isinstance(recusa, cli.LimiteDoClaude)
    assert "3 chamadas seguidas falharam" in str(recusa)
    assert "o CLI caiu" in str(recusa)
    assert "Retomar o Claude" in str(recusa)
    assert isinstance(await _tentar(agy), cli.ClaudeCliError), "o Gemini não foi suspenso"


@pytest.mark.asyncio
async def test_a_recusada_nao_vira_registro_nem_passa_pela_fila(falso, registros, monkeypatch):
    for _ in range(N):
        await _tentar()
    anunciadas = []
    monkeypatch.setattr(TarefasAtivas, "iniciar", lambda *a, **_k: anunciadas.append(a))

    await _tentar()

    assert len(registros) == N
    assert anunciadas == []


@pytest.mark.asyncio
async def test_uma_chamada_sozinha_pode_tentar_de_novo_sem_suspender(falso, monkeypatch):
    monkeypatch.setattr(settings, "claude_cli_retries", 4)
    falso.decidir = lambda n: _falha(transient=True) if n < 5 else "ok"

    assert await _tentar() == "ok"
    assert falso.execucoes == 5
    assert disjuntor_ia.suspensoes() == []


@pytest.mark.asyncio
async def test_so_falha_seguida_conta_e_o_sucesso_zera(falso):
    falso.decidir = lambda n: "ok" if n == N else _falha()

    for _ in range(2 * N - 1):
        await _tentar()
    assert disjuntor_ia.suspensoes() == []

    await _tentar()
    assert [s.falhas for s in disjuntor_ia.suspensoes()] == [N]


@pytest.mark.asyncio
async def test_resposta_que_nao_e_json_tambem_conta(falso):
    falso.decidir = lambda _n: "prefiro conversar"

    for _ in range(N):
        with pytest.raises(ValueError):
            await cli.generate_json("p", model="m")

    assert disjuntor_ia.suspensoes()[0].causa == causa_da_falha.RESPOSTA_INVALIDA
    with pytest.raises(cli.ClaudeSuspenso):
        await cli.generate_json("p", model="m")
    assert falso.execucoes == N


@pytest.mark.asyncio
async def test_cancelar_nao_conta_como_falha(falso, monkeypatch):
    async def nunca_termina(*_a, **_k):
        await asyncio.Event().wait()

    monkeypatch.setattr(cli.processos_em_voo, "em_thread_cancelavel", nunca_termina)
    for _ in range(N + 1):
        tarefa = asyncio.create_task(cli.generate_text("p", model="m"))
        await asyncio.sleep(0)
        tarefa.cancel()
        with pytest.raises(asyncio.CancelledError):
            await tarefa

    assert disjuntor_ia.suspensoes() == []


@pytest.mark.asyncio
async def test_retomar_libera_e_a_proxima_falha_suspende_de_novo(falso):
    for _ in range(N):
        await _tentar()

    disjuntor_ia.retomar("claude")
    await _tentar()
    assert falso.execucoes == N + 1
    assert isinstance(await _tentar(), disjuntor_ia.IaSuspensa)

    disjuntor_ia.retomar("claude")
    falso.decidir = lambda _n: "ok"
    assert await _tentar() == "ok"
    falso.decidir = lambda _n: _falha()
    await _tentar()
    assert disjuntor_ia.suspensoes() == [], "o sucesso zerou a contagem"


async def _da_analise(monkeypatch, cortes: list[str]) -> None:
    monkeypatch.setattr(depois_da_analise, "FOLGA_ENTRE_CORTES_SEG", 0)
    depois_da_analise.disparar_trechos_dos_cortes_novos("proj-578", cortes, "claude")


async def _do_botao(monkeypatch, cortes: list[str]) -> None:
    async def todos(_projeto_id, provider):
        for corte in cortes:
            try:
                await CorteService.gerar_trechos_via_claude(corte, provider)
            except Exception:  # noqa: BLE001, S110 — como o lote de verdade
                pass

    async def com_fala(*_a):
        return None

    monkeypatch.setattr(CorteService, "analisar_desvios_todos_impl", todos)
    monkeypatch.setattr(trechos_com_legenda, "garantir_legenda_com_fala", com_fala)
    await trechos_com_legenda.iniciar_trechos_de_todos(None, "proj-578")


@pytest.mark.asyncio
@pytest.mark.parametrize("disparar", [_da_analise, _do_botao])
async def test_o_lote_de_trechos_espera_o_retomar_e_continua_de_onde_parou(
    falso, monkeypatch, disparar
):
    prontos: list[str] = []

    async def gerar(corte_id, _provider):
        await cli.generate_text("p", model="m")
        prontos.append(corte_id)

    monkeypatch.setattr(CorteService, "gerar_trechos_via_claude", staticmethod(gerar))
    await disparar(monkeypatch, ["1", "2", "3", "4", "5"])

    await _ate(lambda: bool(disjuntor_ia.suspensoes()))
    await asyncio.sleep(0.05)
    assert (falso.execucoes, prontos) == (N, [])

    falso.decidir = lambda _n: "ok"
    disjuntor_ia.retomar("claude")
    await _ate(lambda: prontos == ["4", "5"])
    assert falso.execucoes == 5


@pytest.mark.asyncio
async def test_suspender_de_novo_no_meio_do_lote_nao_perde_quem_ainda_nao_foi(falso, monkeypatch):
    """Cada corte da fila é chamado uma vez: nem pulado, nem repetido, a cada "Retomar"."""
    chamados: list[str] = []

    async def gerar(corte_id, _provider):
        await cli.generate_text(corte_id, model="m")

    def anota(prompt, **_k):
        chamados.append(prompt)
        return falso()

    monkeypatch.setattr(CorteService, "gerar_trechos_via_claude", staticmethod(gerar))
    monkeypatch.setattr(cli, "_run_sync", anota)
    await _da_analise(monkeypatch, ["1", "2", "3", "4", "5", "6"])
    await _ate(lambda: bool(disjuntor_ia.suspensoes()))

    disjuntor_ia.retomar("claude")
    await _ate(lambda: len(chamados) == 4 and bool(disjuntor_ia.suspensoes()))
    falso.decidir = lambda _n: "ok"
    disjuntor_ia.retomar("claude")
    await _ate(lambda: "proj-578" not in depois_da_analise._pendentes)

    assert chamados == ["1", "2", "3", "4", "5", "6"]
    assert disjuntor_ia.suspensoes() == []


def test_reiniciar_no_meio_da_suspensao_descarta_o_lote_e_deixa_pedir_de_novo(falso, monkeypatch):
    """A espera vive na memória: o app que volta não lembra dela, nem fica preso a ela."""
    prontos: list[str] = []

    async def gerar(corte_id, _provider):
        await cli.generate_text("p", model="m")
        prontos.append(corte_id)

    monkeypatch.setattr(CorteService, "gerar_trechos_via_claude", staticmethod(gerar))

    async def ate_suspender():
        await _da_analise(monkeypatch, ["1", "2", "3", "4", "5"])
        await _ate(lambda: bool(disjuntor_ia.suspensoes()))

    async def app_de_volta():
        assert disjuntor_ia.suspensoes() == []
        await asyncio.sleep(0.05)
        assert (falso.execucoes, prontos) == (N, []), "o lote interrompido não volta sozinho"
        await _da_analise(monkeypatch, ["4", "5"])
        await _ate(lambda: prontos == ["4", "5"])

    # Cada `asyncio.run` encerra o que estava em voo, como o processo que fecha.
    asyncio.run(ate_suspender())
    falso.decidir = lambda _n: "ok"
    asyncio.run(app_de_volta())


@pytest.mark.asyncio
async def test_o_ranking_para_e_deixa_o_resto_pendente(falso, monkeypatch):
    async def comentarios(*_a, **_k):
        return [youtube.ComentarioTopo(autor="a", texto="ótima", likes=1, publicado_em="")]

    monkeypatch.setattr(sentimento_do_ranking, "buscar_top_comentarios", comentarios)
    lives = [f"v{i}" for i in range(10)]

    notas = await sentimento_do_ranking.LoteDeSentimentos().avaliar(lives, {}, {})

    assert falso.execucoes == N
    assert sum(nota.pendente for nota in notas.values()) == 10 - N


@pytest.mark.asyncio
async def test_erro_que_nao_e_do_cli_tambem_conta(falso):
    falso.decidir = lambda _n: PedidoInvalido("quebrou por dentro")
    for _ in range(N):
        await _tentar()
    assert isinstance(await _tentar(), disjuntor_ia.IaSuspensa)


def test_a_rota_mostra_a_suspensao_e_o_retomar_a_encerra(falso):
    from app.main import app
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    assert "/api/fila-de-ia/suspensoes" in app.openapi()["paths"]

    so_a_rota = FastAPI()
    so_a_rota.include_router(rota.router)

    @so_a_rota.post("/falhar")
    async def falhar():
        await _tentar(contexto=cli.LlmCallContext(etapa="trechos-expert"))

    with TestClient(so_a_rota) as http:
        assert http.get("/suspensoes").json() == {"suspensoes": []}
        for _ in range(N):
            http.post("/falhar")

        [suspensao] = http.get("/suspensoes").json()["suspensoes"]
        assert suspensao.pop("desde")
        assert suspensao == {
            "provider": "claude",
            "nome": "Claude",
            "falhas": N,
            "causa": "codigo_de_saida",
            "mensagem": "o CLI caiu",
            "etapa": "Gerando trechos a remover",
        }
        assert http.post("/claude/retomar").json() == {"suspensoes": []}
        assert http.get("/suspensoes").json() == {"suspensoes": []}
        assert http.post("/outro/retomar").status_code == 422
