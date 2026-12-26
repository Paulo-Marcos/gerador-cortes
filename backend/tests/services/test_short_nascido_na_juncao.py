"""O que nasce entre a junção com um corte de bruto antigo e o bruto novo (RN-72, RN-73).

A tela que marcou ainda mostra o corte de antes. Se é o começo do corte juntado que não diz
de que trechos saiu, não há como saber que fala o operador viu.
"""

from datetime import datetime
from types import SimpleNamespace

import pytest
from app.models import Short
from app.services import capa_short, fala_do_bruto, shorts
from app.services.corte import CorteService
from app.services.regioes_do_bruto import ler_aviso as ler_aviso_das_regioes

from tests.services.test_juncao_com_bruto_antigo import _bruto_antigo_do_c2
from tests.services.test_layout_segue_o_trecho import bancada, comp  # noqa: F401 — fixture
from tests.services.test_short_depois_da_troca import _perder_o_registro
from tests.services.test_short_segue_o_trecho import _sugestao, fabrica  # noqa: F401 — fixture


async def _criar_a_mao(f) -> str:
    async with f.b.sessoes() as db:
        corte = await db.get(shorts.Corte, "c1")
        corte.duracao_clip_seg = 100.0
        await db.commit()
    return (await shorts.criar_manual("c1", inicio_seg=40, fim_seg=60))["id"]


async def _pela_ia(_f) -> str:
    contexto = SimpleNamespace(corte_id="c1", projeto_id="p1")
    return (await shorts.registrar_sugestoes(contexto, _sugestao(40, 60)))[0]["id"]


async def _aviso(f, short_id):
    return (await f.lido(short_id))["aviso_do_trecho"]


@pytest.mark.asyncio
@pytest.mark.parametrize("criar", [_criar_a_mao, _pela_ia])
@pytest.mark.parametrize("remarca", [False, True])
async def test_o_short_criado_antes_do_bruto_juntado_pede_para_conferir(fabrica, criar, remarca):  # noqa: F811
    await fabrica.b.gerar_bruto("c2")
    await fabrica.b.gerar_bruto()
    await _perder_o_registro(fabrica.b)
    await fabrica.b.remover_trecho((1010, 1020))
    await CorteService.juntar_cortes("c1", "c2")
    short_id = await criar(fabrica)
    if remarca:
        await shorts.atualizar_short(short_id, shorts.AtualizarShortDTO(inicio_seg=45.0))
    await fabrica.b.gerar_bruto()
    assert (await _aviso(fabrica, short_id))["sem_registro"] is True


@pytest.mark.asyncio
async def test_com_o_comeco_conhecido_o_short_novo_nao_avisa(fabrica):  # noqa: F811
    """O antigo é o segundo corte, e a tela de antes da junção mostrava o primeiro."""
    await fabrica.b.gerar_bruto()
    await _bruto_antigo_do_c2(fabrica.b)
    await CorteService.juntar_cortes("c1", "c2")
    short_id = await _criar_a_mao(fabrica)
    await fabrica.b.gerar_bruto()
    assert await _aviso(fabrica, short_id) is None


@pytest.mark.asyncio
async def test_o_short_criado_depois_do_bruto_novo_nao_avisa(fabrica):  # noqa: F811
    await fabrica.b.gerar_bruto("c2")
    await fabrica.b.gerar_bruto()
    await _perder_o_registro(fabrica.b)
    await CorteService.juntar_cortes("c1", "c2")
    await fabrica.b.gerar_bruto()
    short_id = await _criar_a_mao(fabrica)
    await fabrica.b.remover_trecho((1010, 1020))
    await fabrica.b.gerar_bruto()
    assert await _aviso(fabrica, short_id) is None


@pytest.mark.asyncio
async def test_a_regiao_desenhada_antes_do_bruto_juntado_pede_para_conferir(bancada):  # noqa: F811
    await bancada.gerar_bruto()
    await bancada.gerar_bruto("c2")
    await _perder_o_registro(bancada)
    await CorteService.juntar_cortes("c1", "c2")
    await bancada.marcar(comp(40, 60))
    await bancada.gerar_bruto()
    assert ler_aviso_das_regioes((await bancada.corte()).layout_na_live)["sem_registro"] is True


@pytest.mark.asyncio
async def test_remarcar_o_short_do_corte_antigo_que_veio_por_ultimo(fabrica):  # noqa: F811
    await fabrica.b.gerar_bruto()
    await fabrica.marcar((10, 20), corte_id="c2")
    await _bruto_antigo_do_c2(fabrica.b)
    await CorteService.juntar_cortes("c1", "c2")
    async with fabrica.b.sessoes() as db:
        (await db.get(shorts.Corte, "c1")).duracao_clip_seg = 160.0
        await db.commit()
    await shorts.atualizar_short("s1", shorts.AtualizarShortDTO(inicio_seg=112.0))
    await fabrica.b.gerar_bruto()
    assert (await _aviso(fabrica, "s1"))["sem_registro"] is True


async def _juntar_o_c3(f):
    async with f.b.sessoes() as db:
        c3 = {"numero": 3, "titulo_proposto": "c3", "inicio_seg": 1200.0, "fim_seg": 1250.0}
        db.add(shorts.Corte(id="c3", projeto_id="p1", **c3))
        await db.commit()
    await f.b.gerar_bruto("c3")
    await CorteService.juntar_cortes("c1", "c3")


async def _enviar_a_arte(f):
    f.monkeypatch.setattr(capa_short, "AsyncSessionLocal", f.b.sessoes)
    async with f.b.sessoes() as db:
        short_id = await db.scalar(shorts.select(Short.id))
    await capa_short.subir_arte(short_id, b"arte", "arte.png")


@pytest.mark.asyncio
@pytest.mark.parametrize("no_meio", [_juntar_o_c3, _enviar_a_arte])
async def test_o_que_acontece_antes_do_bruto_nao_tira_o_pedido(fabrica, monkeypatch, no_meio):  # noqa: F811
    fabrica.monkeypatch = monkeypatch
    await fabrica.b.gerar_bruto("c2")
    await _perder_o_registro(fabrica.b)
    await fabrica.b.remover_trecho((1010, 1020))
    await CorteService.juntar_cortes("c1", "c2")
    short_id = await _criar_a_mao(fabrica)
    await no_meio(fabrica)
    await fabrica.b.gerar_bruto()
    assert (await _aviso(fabrica, short_id))["sem_registro"] is True


@pytest.mark.asyncio
@pytest.mark.parametrize("com_bruto", [(), ("c2",)])
async def test_o_corte_que_nunca_teve_bruto_nao_e_bruto_antigo(bancada, com_bruto):  # noqa: F811
    async with bancada.sessoes() as db:
        c1 = await db.get(shorts.Corte, "c1")
        c1.arquivo_clip_path = ""
        await db.commit()
    for corte_id in com_bruto:
        await bancada.gerar_bruto(corte_id)
    await CorteService.juntar_cortes("c1", "c2")
    await bancada.marcar(comp(40, 60))
    assert ler_aviso_das_regioes((await bancada.corte()).layout_na_live) is None
    await bancada.gerar_bruto()
    assert ler_aviso_das_regioes((await bancada.corte()).layout_na_live) is None


@pytest.mark.asyncio
async def test_remarcar_o_short_conhecido_nao_cria_duvida(fabrica):  # noqa: F811
    """O começo é suposto, mas o short já existia, e o corte dele tem registro."""
    await fabrica.b.gerar_bruto()
    await _perder_o_registro(fabrica.b)
    await fabrica.b.gerar_bruto("c2")
    await fabrica.marcar((10, 20), corte_id="c2")
    await CorteService.juntar_cortes("c1", "c2")
    async with fabrica.b.sessoes() as db:
        (await db.get(shorts.Corte, "c1")).duracao_clip_seg = 160.0
        await db.commit()
    await shorts.atualizar_short("s1", shorts.AtualizarShortDTO(inicio_seg=112.0))
    await fabrica.b.gerar_bruto()
    assert await _aviso(fabrica, "s1") is None


@pytest.mark.asyncio
async def test_o_comeco_suposto_atravessa_a_segunda_juncao(fabrica):  # noqa: F811
    async with fabrica.b.sessoes() as db:
        c3 = {"numero": 3, "titulo_proposto": "c3", "inicio_seg": 1200.0, "fim_seg": 1250.0}
        db.add(shorts.Corte(id="c3", projeto_id="p1", **c3))
        await db.commit()
    for corte_id in ("c1", "c2", "c3"):
        await fabrica.b.gerar_bruto(corte_id)
    await _perder_o_registro(fabrica.b)
    await CorteService.juntar_cortes("c1", "c2")
    await CorteService.juntar_cortes("c1", "c3")
    short_id = await _criar_a_mao(fabrica)
    await fabrica.b.gerar_bruto()
    assert (await _aviso(fabrica, short_id))["sem_registro"] is True


@pytest.mark.asyncio
async def test_juntar_nao_e_editar_os_shorts_do_primeiro(fabrica):  # noqa: F811
    """A data ordena os prontos e escolhe os ganchos recentes: é do que o operador mexeu."""
    antiga = datetime(2020, 1, 1)
    await fabrica.b.gerar_bruto()
    await fabrica.b.gerar_bruto("c2")
    await fabrica.marcar(atualizado_em=antiga)
    await CorteService.juntar_cortes("c1", "c2")
    assert (await fabrica.short()).atualizado_em == antiga


def test_a_fala_do_bruto_com_blocos_fora_de_ordem():
    da_live = [{"start": s, "end": s + 1, "texto": f"p{s}"} for s in range(1000, 1500)]
    trechos = [(1450.0, 1453.0), (1000.0, 1002.0), (1220.0, 1221.0)]
    falas = fala_do_bruto._falas_dos_trechos(da_live, trechos)
    assert [f["texto"] for f in falas] == ["p1450", "p1451", "p1452", "p1000", "p1001", "p1220"]
