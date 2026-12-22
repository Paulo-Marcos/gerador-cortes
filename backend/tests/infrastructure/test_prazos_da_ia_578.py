"""Cada etapa espera o que o trabalho dela pede, e não até 30 min (#578)."""

from __future__ import annotations

import itertools

import pytest
from app.config import settings
from app.infrastructure import anthropic_api_client as api
from app.infrastructure import antigravity_cli_client as agy
from app.infrastructure import claude_cli_client as cli
from app.infrastructure import llm_calls_store, tentativas_do_cli
from app.infrastructure.prazos_da_ia import _TETO_POR_ETAPA, _TETO_TIMEOUT_SEG
from app.services.canal import editorial_skills

_MINUTO = 60.0


@pytest.fixture(autouse=True)
def sem_telemetria(monkeypatch):
    monkeypatch.setattr(llm_calls_store, "gravar_llm_call", lambda _registro: None)
    monkeypatch.setattr(settings, "claude_cli_enabled", True)


@pytest.fixture
def prazos(monkeypatch):
    """Os prazos com que o processo (ou a API) foi de fato chamado."""
    vistos: list[float] = []

    def roda(*_a, timeout, **_k):
        vistos.append(timeout)
        return {"result": "ok", "response": "ok"}

    async def chama(_parametros, limite):
        vistos.append(limite)
        raise RuntimeError("basta o prazo")

    monkeypatch.setattr(cli, "_run_sync", roda)
    monkeypatch.setattr(agy, "_run_sync", roda)
    monkeypatch.setattr(api, "_chamar", chama)
    return vistos


def _etapa(nome: str | None) -> cli.LlmCallContext:
    return cli.LlmCallContext(etapa=nome)


@pytest.mark.asyncio
@pytest.mark.parametrize("modulo", [cli, agy, api])
async def test_o_sentimento_do_ranking_espera_tres_minutos_em_todo_cliente(prazos, modulo):
    try:
        await modulo.generate_text("x" * 9000, model="m", contexto=_etapa("sentimento-ranking"))
    except RuntimeError:
        pass

    assert prazos == [3 * _MINUTO]


@pytest.mark.asyncio
async def test_prompt_enorme_para_no_teto_da_etapa_e_a_analise_segue_com_meia_hora(prazos):
    enorme = "x" * 400_000
    for etapa in ("trechos-expert", "cortador-expert", "etapa-nova", None):
        await cli.generate_text(enorme, model="m", timeout=300.0, contexto=_etapa(etapa))

    assert prazos == [15 * _MINUTO, 30 * _MINUTO, 30 * _MINUTO, 30 * _MINUTO]


@pytest.mark.asyncio
async def test_o_prompt_de_trechos_medido_continua_com_a_mesma_folga(prazos):
    await cli.generate_text(
        "x" * 19_870, model="m", timeout=300.0, contexto=_etapa("trechos-expert")
    )
    assert prazos == [pytest.approx(449.0, abs=0.1)]


@pytest.mark.asyncio
async def test_o_timeout_que_o_operador_pos_na_skill_vence_o_teto_da_etapa(prazos):
    await cli.generate_text(
        "x" * 1000, model="m", timeout=1200.0, contexto=_etapa("trechos-expert")
    )
    assert prazos == [1200.0]


def test_toda_skill_tem_teto_proprio_menos_a_analise_da_live():
    """Skill nova sem teto cairia nos 30 min sem ninguém decidir isso."""
    skills = {skill.key for skill in editorial_skills._CATALOGO}
    assert skills - set(_TETO_POR_ETAPA) == {"cortador-expert"}
    assert max(_TETO_POR_ETAPA.values()) < _TETO_TIMEOUT_SEG


@pytest.mark.asyncio
@pytest.mark.parametrize(("duracao_s", "execucoes"), [(200, 1), (100, 2), (1, 5)])
async def test_falha_lenta_nao_repete_depois_de_gastar_o_prazo(monkeypatch, duracao_s, execucoes):
    """Prazo de 180 s: a que falhou aos 200 s não repete; as rápidas seguem com 5."""
    relogio = itertools.count(step=duracao_s)
    monkeypatch.setattr(tentativas_do_cli, "time", _Relogio(relogio))
    monkeypatch.setattr(cli, "_backoff", lambda _tentativa: 0.0)
    monkeypatch.setattr(settings, "claude_cli_retries", 4)
    feitas = []

    def cai(*_a, **_k):
        feitas.append(1)
        raise cli.ClaudeCliError("sobrecarga", transient=True)

    monkeypatch.setattr(cli, "_run_sync", cai)

    with pytest.raises(cli.ClaudeCliError):
        await cli.generate_text("p", model="m", contexto=_etapa("sentimento-ranking"))

    assert len(feitas) == execucoes


class _Relogio:
    """O `time` do módulo, com cada leitura andando a duração de uma tentativa."""

    def __init__(self, leituras) -> None:
        self._leituras = leituras

    def monotonic(self) -> float:
        return float(next(self._leituras))
