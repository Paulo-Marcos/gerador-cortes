"""Issue #577: a rodada vazia fica marcada no log e a API do corte a conta (RN-50).

A IA é falsa; o serviço, o banco (em memória) e a serialização do corte são os de verdade.
"""

from __future__ import annotations

import json
import logging
import sys

import pytest
import pytest_asyncio
from app import database
from app.models import Base, Corte, Projeto
from app.routers.cortes_helpers import _corte_to_dict
from app.routers.cortes_schemas import CorteResponse
from app.services.claude_ia import ClaudeIaService
from app.services.corte import CorteService
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

TRECHO = {"inicio_hms": "00:01:00", "fim_hms": "00:01:20", "motivo": "tangente"}


@pytest_asyncio.fixture
async def fabrica(monkeypatch):
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    f = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    original = database.AsyncSessionLocal
    for modulo in list(sys.modules.values()):
        if getattr(modulo, "AsyncSessionLocal", None) is original:
            monkeypatch.setattr(modulo, "AsyncSessionLocal", f)

    async def sem_sincronia(_corte_id):
        return None

    monkeypatch.setattr(CorteService, "sincronizar_transcricao_corte", staticmethod(sem_sincronia))
    fala = json.dumps([{"start": 0, "end": 4, "texto": "fala"}])
    async with f() as db:
        db.add(Projeto(id="p1", youtube_url="u"))
        for numero, (corte_id, fim) in enumerate({"longo": 600.0, "curto": 200.0}.items(), 1):
            db.add(
                Corte(
                    id=corte_id,
                    projeto_id="p1",
                    numero=numero,
                    inicio_seg=0.0,
                    fim_seg=fim,
                    transcricao_corte=fala,
                )
            )
        await db.commit()
    yield f
    await engine.dispose()


@pytest.fixture
def rodar(fabrica, monkeypatch):
    """Roda uma geração em que a IA devolve `desvios`; responde o corte como a API o dá."""

    async def _rodar(provedor, desvios: list[dict], corte_id="longo", conferir=()):
        async def gerar(*_a, **_k):
            return {"desvios": desvios, "conferir": list(conferir)}

        monkeypatch.setattr(ClaudeIaService, "gerar_desvios", staticmethod(gerar))
        resultado = await CorteService.gerar_trechos_via_claude(corte_id, provedor)
        async with fabrica() as db:
            corte = await db.get(Corte, corte_id)
            log = json.loads(corte.trechos_geracoes_log)
            resposta = CorteResponse.model_validate(_corte_to_dict(corte))
        return resultado, log, resposta

    return _rodar


@pytest.mark.asyncio
async def test_a_rodada_vazia_fica_marcada_no_log_com_o_provedor(rodar, caplog):
    with caplog.at_level(logging.INFO, logger="app.services.riscados_do_corte"):
        resultado, log, resposta = await rodar("gemini", [])

    # Lista vazia segue sendo resposta válida: nada de erro, a rodada conta.
    assert resultado == {"total_desvios": 0, "novos": 0}
    assert (log[-1]["vazia"], log[-1]["provedor"]) == (True, "gemini")
    assert resposta.provedores_sem_trechos == ["gemini"]
    assert any(
        "rodada vazia" in r.getMessage() and "gemini" in r.getMessage() for r in caplog.records
    )


@pytest.mark.asyncio
async def test_o_outro_provedor_com_trechos_encerra_o_aviso(rodar):
    await rodar("gemini", [])
    _, log, resposta = await rodar("claude", [TRECHO])

    assert [r["vazia"] for r in log] == [True, False]
    assert resposta.provedores_sem_trechos == []


@pytest.mark.asyncio
async def test_os_dois_provedores_vazios_chegam_a_tela(rodar):
    await rodar("gemini", [])
    _, _, resposta = await rodar("claude", [])

    assert resposta.provedores_sem_trechos == ["claude", "gemini"]


@pytest.mark.asyncio
async def test_a_ia_que_so_repetiu_trecho_marcado_nao_fez_rodada_vazia(rodar):
    await rodar("claude", [TRECHO])
    resultado, log, resposta = await rodar("claude", [TRECHO])

    assert resultado["novos"] == 0
    assert log[-1]["vazia"] is False
    assert resposta.provedores_sem_trechos == []


IMPRECISAO = {**TRECHO, "tipo": "IMPRECISAO", "motivo": "Possível imprecisão: a data"}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("desvios", "conferir"),
    [
        ([IMPRECISAO], []),
        ([], [IMPRECISAO]),
        ([{"motivo": "trecho que veio sem as bordas"}], []),
    ],
    ids=["imprecisao-nos-desvios", "chave-conferir", "sem-bordas"],
)
async def test_a_ia_que_propos_algo_nao_fez_rodada_vazia(rodar, desvios, conferir):
    """Nada disso vira trecho no corte, mas a IA respondeu: dizer "voltou vazia" seria falso."""
    resultado, log, resposta = await rodar("gemini", desvios, conferir=conferir)

    assert resultado["novos"] == 0
    assert log[-1]["vazia"] is False
    assert resposta.provedores_sem_trechos == []


@pytest.mark.asyncio
async def test_rodada_com_todas_as_citacoes_recusadas_nao_e_vazia(rodar, fabrica):
    palavras = [{"inicio_seg": 60.0 + i, "texto": p} for i, p in enumerate("a fala real".split())]
    fala = [{"start": 60, "end": 64, "texto": "a fala real", "palavras": palavras}]
    async with fabrica() as db:
        (await db.get(Projeto, "p1")).transcricao_raw = json.dumps(fala)
        await db.commit()
    inventada = {**TRECHO, "inicio_texto": "frase inventada", "fim_texto": "que ninguém disse"}

    resultado, log, resposta = await rodar("gemini", [inventada])

    assert resultado == {"total_desvios": 0, "novos": 0, "recusados": 1}
    assert log[-1]["vazia"] is False
    assert resposta.provedores_sem_trechos == []


@pytest.mark.asyncio
async def test_corte_curto_marca_no_log_mas_nao_avisa(rodar):
    _, log, resposta = await rodar("gemini", [], corte_id="curto")

    assert log[-1]["vazia"] is True
    assert resposta.provedores_sem_trechos == []
