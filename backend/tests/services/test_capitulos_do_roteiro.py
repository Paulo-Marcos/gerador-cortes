"""No vídeo montado, os capítulos são as perguntas do roteiro (RN-77).

A bancada é a dos capítulos da RN-74: o corte vai de 1000 s a 1100 s. Aqui a "live" é o
vídeo montado, com passagens de 1000 s (fora do corte), 40 s, 5 s, 25 s e 30 s.
"""

from dataclasses import replace

import pytest
from app.domain.passagem.montagem import ItemDaMontagem, itens_para_json
from app.domain.passagem.video_montado import VideoMontado
from app.models import Montagem, Projeto, Tema
from app.services import capitulos_do_roteiro
from app.services.metadados import MetadadosService

from tests.services.test_capitulos_seguem_o_video import (
    _DA_IA,
    _descricao,
    _gerar_metadados,
    _linhas,
    bancada,
    corte,
)

__all__ = ["bancada", "corte"]

_DURACOES = [1000, 40, 5, 25, 30]
_PERGUNTAS = ["Antes?", "O que é?", "", "Por quê?", "E daí?"]
_DO_ROTEIRO = ["00:00 O que é?", "00:45 Por quê?", "01:10 E daí?"]
_DA_LISTA_DA_IA = ["00:00 Assunto A", "00:30 Assunto B", "01:20 Assunto C"]


def _itens(perguntas) -> list[ItemDaMontagem]:
    return [
        ItemDaMontagem(f"p{n}", f"v{n}", "", "", "", 100.0, 100.0 + dura, "", pergunta)
        for n, (dura, pergunta) in enumerate(zip(_DURACOES, perguntas, strict=True))
    ]


@pytest.fixture
def montado(corte, monkeypatch):  # noqa: F811
    monkeypatch.setattr(capitulos_do_roteiro, "AsyncSessionLocal", corte.sessoes)

    async def _montar(perguntas=_PERGUNTAS, roteiro_de_agora=None, com_bruto=True):
        async with corte.sessoes() as db:
            projeto = await db.get(Projeto, "p1")
            projeto.montagem = VideoMontado("t1", "Tema", _itens(perguntas)).para_json()
            if roteiro_de_agora is not None:
                db.add(Tema(id="t1", nome="Tema", chave="tema"))
                db.add(Montagem(id="m1", tema_id="t1", itens=itens_para_json(roteiro_de_agora)))
            await db.commit()
        if com_bruto:
            await corte.gerar_bruto()

    corte.montar = _montar
    return corte


@pytest.mark.asyncio
async def test_os_capitulos_sao_as_perguntas_de_cada_passagem(montado, monkeypatch):
    await montado.montar()
    await _gerar_metadados(monkeypatch)
    assert _linhas(await _descricao(montado)) == _DO_ROTEIRO


@pytest.mark.asyncio
async def test_e_seguem_o_corte_como_os_outros(montado, monkeypatch):
    await montado.montar()
    await _gerar_metadados(monkeypatch)
    await montado.remover_trecho((1010, 1030))
    await montado.gerar_bruto()
    assert _linhas(await _descricao(montado)) == [
        "00:00 O que é?",
        "00:25 Por quê?",
        "00:50 E daí?",
    ]


@pytest.mark.asyncio
async def test_no_modo_manual_tambem_e_depois_de_o_corte_mudar(montado):
    await montado.montar()
    await montado.remover_trecho((1010, 1030))
    await montado.gerar_bruto()
    await MetadadosService.substituir_resultado_meta("c1", dict(_DA_IA))
    assert _linhas(await _descricao(montado))[1:] == ["00:25 Por quê?", "00:50 E daí?"]


@pytest.mark.asyncio
async def test_colado_a_mao_segue_o_corte_depois(montado):
    await montado.montar()
    await MetadadosService.substituir_resultado_meta("c1", dict(_DA_IA))
    await montado.remover_trecho((1010, 1030))
    await montado.gerar_bruto()
    assert _linhas(await _descricao(montado))[1:] == ["00:25 Por quê?", "00:50 E daí?"]


@pytest.mark.asyncio
async def test_o_bruto_que_sai_enquanto_a_ia_pensa_nao_conta_duas_vezes(montado, monkeypatch):
    await montado.montar()

    async def _tirar_um_trecho():
        await montado.remover_trecho((1010, 1030))
        await montado.gerar_bruto()

    await _gerar_metadados(monkeypatch, _tirar_um_trecho)
    assert _linhas(await _descricao(montado))[1:] == ["00:25 Por quê?", "00:50 E daí?"]


@pytest.mark.asyncio
async def test_metadados_antes_do_primeiro_bruto(montado, monkeypatch):
    await montado.montar(com_bruto=False)
    await montado.remover_trecho((1010, 1030))
    await _gerar_metadados(monkeypatch)
    esperado = ["00:00 O que é?", "00:25 Por quê?", "00:50 E daí?"]
    assert _linhas(await _descricao(montado)) == esperado
    await montado.gerar_bruto()
    assert _linhas(await _descricao(montado)) == esperado


@pytest.mark.asyncio
async def test_vale_a_pergunta_como_esta_agora(montado, monkeypatch):
    agora = _itens(_PERGUNTAS)
    agora[3] = replace(agora[3], pergunta="Por que mesmo?")
    await montado.montar(roteiro_de_agora=agora)
    await _gerar_metadados(monkeypatch)
    assert _linhas(await _descricao(montado))[1] == "00:45 Por que mesmo?"


@pytest.mark.asyncio
async def test_roteiro_que_ja_e_de_outro_video_nao_vale(montado, monkeypatch):
    outro = [replace(item, pergunta="Outra?") for item in _itens(_PERGUNTAS)][::-1]
    await montado.montar(roteiro_de_agora=outro)
    await _gerar_metadados(monkeypatch)
    assert _linhas(await _descricao(montado)) == _DO_ROTEIRO


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "perguntas",
    [
        ["", "", "", "", ""],
        ["", "O que é?", "", "", "E daí?"],
        ["", "A?", "Cinco segundos?", "B?", "C?"],
    ],
    ids=["nenhuma", "só duas", "passagem curta demais"],
)
async def test_lista_que_o_youtube_recusaria_fica_a_da_ia(montado, monkeypatch, perguntas):
    await montado.montar(perguntas)
    await _gerar_metadados(monkeypatch)
    assert _linhas(await _descricao(montado)) == _DA_LISTA_DA_IA


@pytest.mark.asyncio
async def test_na_live_comum_nada_muda(montado, monkeypatch):
    await montado.gerar_bruto()
    await _gerar_metadados(monkeypatch)
    assert _linhas(await _descricao(montado)) == _DA_LISTA_DA_IA
