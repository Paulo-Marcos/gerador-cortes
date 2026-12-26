"""Quem fala do vídeo lê a fala do bruto que está em disco, e não a do corte de agora (RN-73).

Remover um trecho muda a transcrição do corte na hora, e o vídeo só quando o bruto é gerado
de novo. Nesse intervalo, a legenda saía adiantada, e a IA escrevia o post, o gancho e a
capa sobre outra fala.
"""

import json
from pathlib import Path

import pytest
from app.infrastructure import trechos_do_bruto
from app.models import Corte, Projeto
from app.services import (
    capa_short,
    legendas_short,
    metadados_short,
    quadros_da_capa,
    shorts,
    transcricao_fiel,
)
from app.services.corte import CorteService

from tests.services.test_layout_segue_o_trecho import bancada  # noqa: F401 — fixture
from tests.services.test_short_segue_o_trecho import fabrica  # noqa: F401 — fixture

pytestmark = pytest.mark.asyncio


@pytest.fixture
def legenda(fabrica, monkeypatch):  # noqa: F811 — a fixture importada
    """As palavras da legenda do short; a live diz uma por segundo, com o segundo por texto."""
    for modulo in (capa_short, metadados_short, quadros_da_capa, transcricao_fiel):
        monkeypatch.setattr(modulo, "AsyncSessionLocal", fabrica.b.sessoes)

    async def preparar():
        async with fabrica.b.sessoes() as db:
            (await db.get(Projeto, "p1")).transcricao_raw = json.dumps(
                [
                    {
                        "start": s,
                        "end": s + 1,
                        "texto": f"p{s}",
                        "palavras": [{"texto": f"p{s}", "inicio_seg": s, "fim_seg": s + 0.9}],
                    }
                    for s in range(1000, 1100)
                ]
            )
            await db.commit()
        await CorteService.sincronizar_transcricao_corte("c1")

    async def ler():
        short = await fabrica.short()
        saida = await legendas_short.montar_do_short("c1", short.inicio_seg, short.fim_seg)
        return [c["text"].strip() for c in saida.captions]

    ler.preparar = preparar
    return ler


def palavras(*trechos):
    return [f"p{s}" for inicio, fim in trechos for s in range(inicio, fim)]


async def test_remover_antes_de_regerar_nao_adianta_a_legenda(fabrica, legenda):  # noqa: F811
    await fabrica.marcar()
    await legenda.preparar()
    assert await legenda() == palavras((1040, 1060))

    await fabrica.b.remover_trecho((1010, 1020))
    assert await fabrica.no_render() == [(1040, 1060)], "o vídeo ainda é o de antes"
    assert await legenda() == palavras((1040, 1060))

    await fabrica.b.gerar_bruto()
    assert await legenda() == palavras((1040, 1060))


async def test_a_fala_removida_fica_na_legenda_enquanto_esta_no_video(fabrica, legenda):  # noqa: F811
    await fabrica.marcar()
    await legenda.preparar()
    await fabrica.b.remover_trecho((1045, 1055))
    assert await legenda() == palavras((1040, 1060))

    await fabrica.b.gerar_bruto()
    assert await legenda() == palavras((1040, 1045), (1055, 1060))


async def test_bruto_sem_registro_segue_a_transcricao_do_corte(fabrica, legenda):  # noqa: F811
    await fabrica.marcar()
    await legenda.preparar()
    corte = await fabrica.b.corte()
    bruto = fabrica.b.projetos / "p1" / "cortes" / "c1" / Path(corte.arquivo_clip_path).name
    trechos_do_bruto.arquivo_do_registro(bruto).unlink()
    assert await legenda() == palavras((1040, 1060))


async def _do_post():
    return (await metadados_short.montar_contexto("s1")).texto_transcricao


async def _do_gancho():
    return (await shorts.montar_contexto_do_gancho("s1")).texto_transcricao


async def _da_capa():
    return (await capa_short.montar_contexto_da_capa("s1")).texto_transcricao


@pytest.mark.parametrize("ler", [_do_post, _do_gancho, _da_capa])
async def test_a_ia_escreve_sobre_a_fala_que_esta_no_video(fabrica, legenda, ler):  # noqa: F811
    await fabrica.marcar()
    await legenda.preparar()
    await fabrica.b.remover_trecho((1010, 1020))
    linhas = (await ler()).splitlines()
    # O recorte leva também a fala que só encosta em cada borda.
    assert (linhas[0], linhas[-1]) == ("[00:00] p1039", "[00:20] p1060")

    await fabrica.b.gerar_bruto()
    assert (await ler()).splitlines() == linhas


async def test_a_sugestao_le_a_fala_no_tempo_do_bruto(fabrica, legenda):  # noqa: F811
    await legenda.preparar()
    await fabrica.b.remover_trecho((1010, 1020))
    contexto = await shorts.montar_contexto("c1")
    assert contexto.bruto == (await fabrica.b.corte()).arquivo_clip_path
    assert "[00:40] p1040" in contexto.texto_transcricao

    await fabrica.b.gerar_bruto()
    assert "[00:30] p1040" in (await shorts.montar_contexto("c1")).texto_transcricao


@pytest.mark.parametrize(("destino", "alvo"), [("youtube", "c1"), ("short", "s1")])
async def test_o_quadro_da_capa_sai_do_momento_da_frase(fabrica, legenda, destino, alvo):  # noqa: F811
    frase = "p1044 p1045 p1046 p1047"
    await fabrica.marcar(gancho=frase)
    await legenda.preparar()
    async with fabrica.b.sessoes() as db:
        (await db.get(Corte, "c1")).frase_gancho_texto = frase
        await db.commit()
    await fabrica.b.remover_trecho((1010, 1020))
    janela = quadros_da_capa._janela(await quadros_da_capa.material_da_capa(destino, alvo))
    assert janela.inicio_seg == 44, "é onde ela está no vídeo em disco"

    await fabrica.b.gerar_bruto()
    janela = quadros_da_capa._janela(await quadros_da_capa.material_da_capa(destino, alvo))
    assert janela.inicio_seg == 34
