"""RN-60: guardar passagens da live para um tema, da rota ao banco.

Banco em arquivo, e não em memória: o pedido em dobro só disputa a escrita com duas
conexões de verdade.
"""

from __future__ import annotations

import asyncio
import json
import sys

import pytest
import pytest_asyncio
from app import database
from app.migrations import migrar_schema
from app.models import Corte, PassagemGuardada, Projeto, Tema
from app.routers import temas as rota
from app.routers.errors import registrar_tratadores
from app.services import passagens
from app.services.analise import AnaliseService
from app.services.projeto import ProjetoService
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

_URL = "https://www.youtube.com/watch?v=abcdefghijk"
# Uma palavra por segundo, de p100 a p199.
_TRANSCRICAO = [
    {
        "start": float(i),
        "end": float(i + 10),
        "texto": " ".join(f"p{i + j}" for j in range(10)),
        "palavras": [{"texto": f"p{i + j}", "inicio_seg": float(i + j)} for j in range(10)],
    }
    for i in range(100, 200, 10)
]


def _palavras(inicio: int, fim: int) -> str:
    return " ".join(f"p{i}" for i in range(inicio, fim))


def _corte(corte_id: str, numero: int, inicio: float, fim: float, **campos) -> Corte:
    return Corte(
        id=corte_id, projeto_id="p1", numero=numero, inicio_seg=inicio, fim_seg=fim, **campos
    )


@pytest_asyncio.fixture
async def sessoes(monkeypatch, tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'canal.db'}")
    async with engine.begin() as conn:
        await migrar_schema(conn)
    fabrica = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    original = database.AsyncSessionLocal
    for modulo in list(sys.modules.values()):
        if getattr(modulo, "AsyncSessionLocal", None) is original:
            monkeypatch.setattr(modulo, "AsyncSessionLocal", fabrica)
    async with fabrica() as db, db.begin():
        db.add(
            Projeto(
                id="p1",
                youtube_url="https://youtu.be/abcdefghijk?t=3",
                data_live="20261020",
                duracao_segundos=1000,
                transcricao_raw=json.dumps(_TRANSCRICAO),
            )
        )
        db.add(_corte("c1", 1, 100.0, 130.0))
        db.add(_corte("c2", 2, 130.0, 160.0))
    yield fabrica
    await engine.dispose()


@pytest_asyncio.fixture
async def api(sessoes):
    app = FastAPI()
    registrar_tratadores(app)
    app.include_router(rota.router, prefix="/api/temas")
    async with AsyncClient(transport=ASGITransport(app), base_url="http://teste") as cliente:
        yield cliente


async def _guardar(api, corte="c1", tema="Platão", inicio=105.0, fim=110.0, **resto):
    corpo = {"tema": tema, "inicio_seg": inicio, "fim_seg": fim, **resto}
    return await api.post(f"/api/temas/passagens-do-corte/{corte}", json=corpo)


async def _do_corte(api, corte="c1") -> list[dict]:
    resposta = await api.get(f"/api/temas/passagens-do-corte/{corte}")
    assert resposta.status_code == 200
    return resposta.json()["passagens"]


async def _todas(sessoes) -> list[PassagemGuardada]:
    async with sessoes() as db:
        return list((await db.execute(select(PassagemGuardada))).scalars())


@pytest.mark.asyncio
async def test_guardar_copia_o_que_a_passagem_precisa(api, sessoes):
    resposta = await _guardar(api, anotacao="  a melhor explicação  ")

    assert resposta.status_code == 200
    assert resposta.json()["ja_guardada"] is False
    (gravada,) = await _todas(sessoes)
    assert (gravada.video_id, gravada.url_da_live) == ("abcdefghijk", _URL)
    assert gravada.data_da_live == "20261020"
    assert (gravada.inicio_seg, gravada.fim_seg) == (105.0, 110.0)
    assert gravada.fala == _palavras(105, 110)
    assert gravada.anotacao == "a melhor explicação"


@pytest.mark.asyncio
async def test_o_corte_inteiro_vai_do_inicio_ao_fim_na_ordem_da_live(api, sessoes):
    """Os desvios e a ordem dos blocos são daquele vídeo: não encolhem nem embaralham."""
    async with sessoes() as db, db.begin():
        db.add(
            _corte(
                "c3",
                3,
                160.0,
                190.0,
                desvios=json.dumps([{"inicio_seg": 165.0, "fim_seg": 170.0, "motivo": "x"}]),
                arranjo_blocos=json.dumps(
                    [{"inicio_seg": 180, "fim_seg": 190}, {"inicio_seg": 160, "fim_seg": 180}]
                ),
            )
        )

    passagem = (await _guardar(api, corte="c3", inicio=160.0, fim=190.0)).json()["passagem"]

    assert (passagem["inicio_seg"], passagem["fim_seg"]) == (160.0, 190.0)
    assert passagem["fala"] == _palavras(160, 190)


@pytest.mark.asyncio
async def test_o_tema_nasce_uma_vez_e_se_reaproveita_sem_caixa_nem_acento(api):
    await _guardar(api, tema="Política internacional")
    await _guardar(api, tema="politica INTERNACIONAL", inicio=111.0, fim=112.0)
    await _guardar(api, tema="Determinismo")

    temas = (await api.get("/api/temas")).json()["temas"]
    assert [t["nome"] for t in temas] == ["Determinismo", "Política internacional"]


@pytest.mark.asyncio
async def test_repetir_nao_duplica_e_a_anotacao_nova_troca_a_antiga(api, sessoes):
    await _guardar(api, anotacao="primeira")

    sem_anotacao = (await _guardar(api, tema="platao")).json()
    assert sem_anotacao["ja_guardada"] is True
    assert sem_anotacao["passagem"]["anotacao"] == "primeira"

    com_outra = (await _guardar(api, anotacao="segunda")).json()
    assert com_outra["ja_guardada"] is True
    assert com_outra["passagem"]["anotacao"] == "segunda"
    assert [p.anotacao for p in await _todas(sessoes)] == ["segunda"]


@pytest.mark.asyncio
async def test_o_mesmo_intervalo_cabe_em_dois_temas(api):
    await _guardar(api, tema="Platão")
    assert (await _guardar(api, tema="Ética")).json()["ja_guardada"] is False
    assert [p["tema"] for p in await _do_corte(api)] == ["Ética", "Platão"]


@pytest.mark.asyncio
async def test_pedidos_ao_mesmo_tempo_guardam_uma_vez_so(sessoes):
    resultados = await asyncio.gather(
        *(passagens.guardar("c1", tema="Platão", inicio_seg=105, fim_seg=110) for _ in range(4))
    )

    assert sorted(r.ja_guardada for r in resultados) == [False, True, True, True]
    assert len(await _todas(sessoes)) == 1


@pytest.mark.asyncio
async def test_a_lista_e_do_pedaco_da_live_que_o_corte_cobre(api):
    await _guardar(api, inicio=105.0, fim=110.0)
    await _guardar(api, inicio=125.0, fim=135.0)  # atravessa para o c2

    assert [p["inicio_seg"] for p in await _do_corte(api, "c1")] == [105.0, 125.0]
    assert [p["inicio_seg"] for p in await _do_corte(api, "c2")] == [125.0]


@pytest.mark.asyncio
async def test_passagem_de_outra_live_nao_aparece(api, sessoes):
    async with sessoes() as db, db.begin():
        db.add(Projeto(id="p2", youtube_url="https://youtu.be/ZZZZZZZZZZZ"))
        db.add(Corte(id="outra", projeto_id="p2", numero=1, inicio_seg=100.0, fim_seg=130.0))
    await _guardar(api)
    assert await _do_corte(api, "outra") == []


@pytest.mark.asyncio
async def test_desfazer_tira_a_passagem_e_o_tema_que_ficou_vazio(api, sessoes):
    primeira = (await _guardar(api)).json()["passagem"]["id"]
    segunda = (await _guardar(api, inicio=111.0, fim=112.0)).json()["passagem"]["id"]

    assert (await api.delete(f"/api/temas/passagens/{primeira}")).status_code == 204
    assert [p["id"] for p in await _do_corte(api)] == [segunda]
    assert len((await api.get("/api/temas")).json()["temas"]) == 1

    assert (await api.delete(f"/api/temas/passagens/{segunda}")).status_code == 204
    async with sessoes() as db:
        assert (await db.execute(select(Tema))).first() is None
    assert (await api.delete(f"/api/temas/passagens/{segunda}")).status_code == 404


@pytest.mark.asyncio
async def test_a_passagem_sobrevive_ao_reanalisar(api, sessoes, monkeypatch):
    monkeypatch.setattr("app.services.analise.fire_and_forget", lambda tarefa, name: tarefa.close())
    await _guardar(api)

    assert await AnaliseService.reanalisar("p1") == 2
    async with sessoes() as db, db.begin():
        db.add(_corte("novo", 1, 100.0, 150.0))

    # O corte novo cobre o mesmo pedaço da live: o operador vê o que já guardou.
    (passagem,) = await _do_corte(api, "novo")
    assert passagem["fala"] == _palavras(105, 110)


@pytest.mark.asyncio
async def test_a_passagem_sobrevive_ao_limpar_e_a_exclusao_da_live(api, sessoes):
    await _guardar(api)

    async with sessoes() as db:
        assert await ProjetoService.limpar_arquivos_projeto("p1", db) is not None
    assert len(await _do_corte(api)) == 1

    async with sessoes() as db:
        assert await ProjetoService.deletar_projeto("p1", db)
    (gravada,) = await _todas(sessoes)
    assert (gravada.url_da_live, gravada.fala) == (_URL, _palavras(105, 110))


@pytest.mark.asyncio
async def test_pedido_que_nao_cabe_volta_com_o_motivo(api, sessoes):
    fora = await _guardar(api, inicio=140.0, fim=150.0)
    assert fora.status_code == 400
    assert "passar por este corte" in fora.json()["detail"]
    assert (await _guardar(api, tema="  ")).status_code == 400
    assert (await _guardar(api, corte="nao-existe")).status_code == 404
    assert await _todas(sessoes) == []


@pytest.mark.asyncio
async def test_o_boot_cria_as_tabelas_no_banco_que_ja_existia(sessoes):
    """ADR-0007/D-701: tabela nova nasce do modelo no boot, sem tocar no que já havia."""
    engine = sessoes.kw["bind"]
    async with engine.begin() as conn:
        await conn.execute(text("DROP TABLE passagens_guardadas"))
        await conn.execute(text("DROP TABLE temas"))
        await migrar_schema(conn)
        await migrar_schema(conn)

    await passagens.guardar("c1", tema="Platão", inicio_seg=105, fim_seg=110)
    assert (await passagens.guardar("c1", tema="Platão", inicio_seg=105, fim_seg=110)).ja_guardada
    async with sessoes() as db:
        assert len((await db.execute(select(Corte.id))).all()) == 2
