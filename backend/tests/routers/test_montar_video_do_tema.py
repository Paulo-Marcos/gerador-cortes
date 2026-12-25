"""RN-66: montar um vídeo com as passagens de um tema, sem perder nada pelo caminho.

As peças vêm do teste do Limpar: banco em arquivo, live de um minuto e ffmpeg de verdade.
"""

# O parâmetro que pede a fixture tem o nome dela.
# ruff: noqa: F401, F811

from __future__ import annotations

import asyncio
import shutil
from datetime import datetime

import pytest
import pytest_asyncio
from app.infrastructure import video_da_passagem
from app.models import Montagem, Projeto, StatusProjeto, Tema
from app.routers import montagens as rota_montagens
from app.services import reinicio_da_live
from sqlalchemy import select

from tests.routers.test_limpar_preserva_as_passagens import (
    _VIDEO,
    _copias,
    _limpar,
    _passagem,
    _semear,
    api,
    live_pronta,
    raiz,
    sessoes,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="precisa do ffmpeg"),
]


@pytest.fixture
def cliente(api):
    api._transport.app.include_router(rota_montagens.router, prefix="/api/montagens")
    return api


@pytest_asyncio.fixture
async def guardadas(sessoes):
    await _semear(sessoes, _passagem("a", 5.0, 9.0), _passagem("b", 30.0, 35.0))


async def _gravar(cliente, *itens: str | dict, tema: str = "t1"):
    corpo = {"itens": [i if isinstance(i, dict) else {"passagem_id": i} for i in itens]}
    return await cliente.put(f"/api/montagens/{tema}", json=corpo)


async def _ler(cliente, tema: str = "t1") -> dict:
    resposta = await cliente.get(f"/api/montagens/{tema}")
    assert resposta.status_code == 200
    return resposta.json()


def _ids(montagem: dict) -> list[str]:
    return [i["passagem_id"] for i in montagem["itens"]]


@pytest.mark.asyncio
async def test_reabre_na_ordem_com_a_pergunta_e_o_papel(cliente, guardadas):
    assert (await _ler(cliente))["itens"] == []
    gravada = await _gravar(
        cliente, {"passagem_id": "b", "pergunta": "E depois?", "papel": "abertura"}, "a"
    )
    assert gravada.status_code == 200

    montagem = await _ler(cliente)

    assert montagem == gravada.json()
    assert (montagem["tema"], _ids(montagem), montagem["sem_video"]) == ("Platão", ["b", "a"], [])
    primeiro = montagem["itens"][0]
    assert (primeiro["pergunta"], primeiro["papel"]) == ("E depois?", "abertura")
    assert (primeiro["inicio_seg"], primeiro["fim_seg"]) == (30.0, 35.0)
    # Outra ordem troca a lista inteira, e a pergunta foi junto com a passagem.
    await _gravar(cliente, "a", {"passagem_id": "b", "pergunta": "E depois?"})
    assert [i["pergunta"] for i in (await _ler(cliente))["itens"]] == ["", "E depois?"]


@pytest.mark.asyncio
async def test_lista_as_comecadas_e_a_vazia_deixa_de_existir(cliente, sessoes, guardadas):
    await _semear(sessoes, _passagem("c", 1.0, 2.0, tema="t2"))
    await _gravar(cliente, "a", "b")
    await _gravar(cliente, "c", tema="t2")
    async with sessoes() as db, db.begin():
        do_outro = await db.scalars(select(Montagem).where(Montagem.tema_id == "t2"))
        do_outro.one().atualizado_em = datetime(2020, 1, 1)

    comecadas = (await cliente.get("/api/montagens")).json()["montagens"]
    assert comecadas == [
        {"tema_id": "t1", "tema": "Platão", "passagem_ids": ["a", "b"]},
        {"tema_id": "t2", "tema": "Ética", "passagem_ids": ["c"]},
    ]

    await _gravar(cliente)
    comecadas = (await cliente.get("/api/montagens")).json()["montagens"]
    assert [m["tema_id"] for m in comecadas] == ["t2"]


@pytest.mark.asyncio
async def test_gravacoes_ao_mesmo_tempo_criam_uma_montagem_so(cliente, sessoes, guardadas):
    respostas = await asyncio.gather(*(_gravar(cliente, i) for i in ("a", "b", "a", "b")))
    assert [r.status_code for r in respostas] == [200] * 4
    async with sessoes() as db:
        assert len((await db.scalars(select(Montagem))).all()) == 1


@pytest.mark.asyncio
async def test_com_duas_do_mesmo_tema_vale_a_mais_recente(cliente, sessoes, guardadas):
    """O banco aceita; a tela mexe na última e a outra fica como está."""
    await _gravar(cliente, "a")
    async with sessoes() as db, db.begin():
        antiga = (await db.scalars(select(Montagem))).one()
        db.add(
            Montagem(id="z", tema_id="t1", itens=antiga.itens, atualizado_em=datetime(2020, 1, 1))
        )
    await _gravar(cliente, "b")
    assert _ids(await _ler(cliente)) == ["b"]
    async with sessoes() as db:
        assert '"a"' in (await db.get_one(Montagem, "z")).itens


@pytest.mark.asyncio
async def test_recusa_passagem_de_outro_tema_e_nada_muda(cliente, sessoes, guardadas):
    await _semear(sessoes, _passagem("c", 1.0, 2.0, tema="t2"))
    await _gravar(cliente, "a")
    assert (await _gravar(cliente, "a", "c")).status_code == 400
    assert _ids(await _ler(cliente)) == ["a"]
    papel = await _gravar(cliente, {"passagem_id": "a", "papel": "vilão"})
    assert papel.status_code == 422


@pytest.mark.asyncio
async def test_tema_que_nao_existe_e_404(cliente):
    assert (await cliente.get("/api/montagens/nada")).status_code == 404
    assert (await _gravar(cliente, tema="nada")).status_code == 404


@pytest.mark.asyncio
async def test_tirar_do_tema_nao_mexe_na_montagem_nem_no_video(cliente, sessoes, raiz, guardadas):
    await _gravar(cliente, "a", "b")
    await _limpar(cliente)
    antes, copias = await _ler(cliente), _copias(raiz)
    assert len(copias) == 2

    for id_ in ("a", "b"):
        assert (await cliente.delete(f"/api/temas/passagens/{id_}")).status_code == 204

    # O tema ficou sem passagem nenhuma e continua, porque a montagem é dele.
    assert await _ler(cliente) == antes
    assert _copias(raiz) == copias
    # E ainda se mexe nela: a cópia vale sem a passagem de origem.
    assert _ids((await _gravar(cliente, "b", "a")).json()) == ["b", "a"]


@pytest.mark.asyncio
async def test_a_ultima_copia_sai_com_o_video_e_o_tema(cliente, sessoes, raiz, guardadas):
    await _gravar(cliente, "a", "b")
    await _limpar(cliente)
    await cliente.delete("/api/temas/passagens/a")

    await _gravar(cliente, "b")
    # "a" não está em lugar nenhum; "b" ainda está no tema.
    assert _copias(raiz) == [video_da_passagem.caminho(_VIDEO, 30.0, 35.0)]

    await _gravar(cliente)
    assert len(_copias(raiz)) == 1
    await cliente.delete("/api/temas/passagens/b")
    assert _copias(raiz) == []
    async with sessoes() as db:
        assert await db.get(Tema, "t1") is None


@pytest.mark.asyncio
async def test_esvaziar_a_montagem_leva_o_tema_que_so_existia_por_ela(cliente, sessoes, guardadas):
    await _gravar(cliente, "a")
    for id_ in ("a", "b"):
        await cliente.delete(f"/api/temas/passagens/{id_}")
    assert (await _gravar(cliente)).status_code == 200
    assert (await cliente.get("/api/montagens/t1")).status_code == 404


@pytest.mark.asyncio
@pytest.mark.parametrize("gesto", ["limpar", "remover"])
async def test_a_live_que_sai_deixa_o_video_do_que_so_a_montagem_usa(
    cliente, raiz, guardadas, gesto
):
    await _gravar(cliente, "a")
    for id_ in ("a", "b"):
        await cliente.delete(f"/api/temas/passagens/{id_}")

    if gesto == "limpar":
        await _limpar(cliente)
    else:
        assert (await cliente.delete("/api/projetos/p1")).status_code == 200

    assert not (raiz / "p1" / "video.mkv").exists()
    assert _copias(raiz) == [video_da_passagem.caminho(_VIDEO, 5.0, 9.0)]
    assert (await _ler(cliente))["sem_video"] == []


@pytest.mark.asyncio
async def test_remover_a_live_grava_o_titulo_na_copia_que_nao_tinha(cliente, sessoes, guardadas):
    """Guardada antes de a live ter título: a remoção é a última chance de saber qual era."""
    com_titulo = _passagem("c", 40.0, 45.0)
    com_titulo.titulo_da_live = "O nome de quando guardei"
    await _semear(sessoes, com_titulo, _passagem("d", 1.0, 2.0, video="outrovideo1"))
    await _gravar(cliente, "a", "c", "d")
    # "a" só existe na montagem: não há no tema de onde copiar o título depois.
    await cliente.delete("/api/temas/passagens/a")
    async with sessoes() as db, db.begin():
        (await db.get_one(Projeto, "p1")).titulo_live = "Platão ao vivo"
        (await db.scalars(select(Montagem))).one().atualizado_em = datetime(2020, 1, 1)

    assert (await cliente.delete("/api/projetos/p1")).status_code == 200

    titulos = [i["titulo_da_live"] for i in (await _ler(cliente))["itens"]]
    assert titulos == ["Platão ao vivo", "O nome de quando guardei", ""]
    # O operador não mexeu no roteiro: ele não sobe na lista dos começados.
    async with sessoes() as db:
        assert (await db.scalars(select(Montagem))).one().atualizado_em == datetime(2020, 1, 1)


@pytest.mark.asyncio
async def test_reiniciar_a_live_nao_toca_no_video_da_montagem(
    cliente, sessoes, raiz, guardadas, monkeypatch
):
    await _gravar(cliente, "a")
    await _limpar(cliente)
    copias = {c: c.stat().st_mtime_ns for c in _copias(raiz)}
    async with sessoes() as db, db.begin():
        (await db.get_one(Projeto, "p1")).status = StatusProjeto.ERRO
    # O download em si vai ao YouTube; o que ele agenda não roda aqui.
    monkeypatch.setattr(
        reinicio_da_live, "fire_and_forget", lambda tarefa, *_, **__: tarefa.close()
    )

    await reinicio_da_live.reiniciar_live("p1")

    assert {c: c.stat().st_mtime_ns for c in _copias(raiz)} == copias


@pytest.mark.asyncio
async def test_diz_quais_estao_sem_video(cliente, raiz, guardadas):
    await _gravar(cliente, "a")
    # Live no disco: há de onde tirar as duas.
    assert (await _ler(cliente))["sem_video"] == []
    (raiz / "p1" / "video.mkv").unlink()
    # Sem live nem cópia: a que está na montagem e a que ainda se pode escolher.
    assert sorted((await _ler(cliente))["sem_video"]) == ["a", "b"]
    copia = video_da_passagem.caminho(_VIDEO, 5.0, 9.0)
    copia.parent.mkdir()
    copia.write_bytes(b"x")
    assert (await _ler(cliente))["sem_video"] == ["b"]
