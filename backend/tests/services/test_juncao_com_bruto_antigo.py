"""Juntar um corte cujo bruto não diz de que trechos saiu (RN-72, RN-73).

A junção supõe os trechos de hoje, e uma remoção ainda não gerada a desmente. A dúvida é
marcada na hora de juntar, quando ainda se sabe de que corte é cada short.
"""

from pathlib import Path

import pytest
from app.infrastructure import trechos_do_bruto
from app.models import Corte, Short
from app.services import shorts_do_bruto
from app.services.corte import CorteService
from app.services.regioes_do_bruto import ler_aviso as ler_aviso_das_regioes

from tests.services.test_layout_segue_o_trecho import bancada, comp  # noqa: F401 — fixture
from tests.services.test_short_depois_da_troca import _perder_o_registro, _trocar
from tests.services.test_short_segue_o_trecho import fabrica  # noqa: F401 — fixture


async def _bruto_antigo_do_c2(b) -> None:
    await b.gerar_bruto("c2")
    pasta = b.projetos / "p1" / "cortes" / "c2"
    trechos_do_bruto.arquivo_do_registro(
        pasta / Path((await b.corte("c2")).arquivo_clip_path).name
    ).unlink()
    async with b.sessoes() as db:
        (await db.get(Corte, "c2")).layout_na_live = ""
        await db.commit()


async def _aviso(f, short_id="s1"):
    return (await f.lido(short_id))["aviso_do_trecho"]


@pytest.mark.asyncio
async def test_o_short_do_fim_do_corte_tambem_pede_para_conferir(fabrica):  # noqa: F811
    """Com 10 s removidos sem gerar, o fim do bruto real passa da duração suposta."""
    await fabrica.b.gerar_bruto("c2")
    await fabrica.renderizado((92, 99))
    await _perder_o_registro(fabrica.b)
    await fabrica.b.remover_trecho((1010, 1020))
    await CorteService.juntar_cortes("c1", "c2")
    await fabrica.b.gerar_bruto()
    aviso = await _aviso(fabrica)
    assert (aviso["sem_registro"], aviso["video_sem_registro"]) == (True, True)


@pytest.mark.asyncio
async def test_remarcar_antes_do_bruto_juntado_nao_cala_o_video(fabrica):  # noqa: F811
    """O corte do short tem registro; o outro não. O vídeo é de antes da coluna."""
    await fabrica.b.gerar_bruto("c1")
    await fabrica.renderizado()
    async with fabrica.b.sessoes() as db:
        (await db.get(Short, "s1")).na_live = ""
        await db.commit()
    await _bruto_antigo_do_c2(fabrica.b)
    await CorteService.juntar_cortes("c1", "c2")
    await fabrica.editar(inicio_seg=50.0)
    await fabrica.b.remover_trecho((1041, 1048))
    await fabrica.b.gerar_bruto()
    assert (await _aviso(fabrica))["video_tem_removido"] is True


@pytest.mark.asyncio
async def test_remarcar_sem_o_bruto_juntado_nao_e_conferir(fabrica):  # noqa: F811
    """Sem o bruto novo, não havia o que olhar: o pedido só sai depois dele."""
    await fabrica.b.gerar_bruto("c2")
    await fabrica.marcar()
    await _perder_o_registro(fabrica.b)
    await CorteService.juntar_cortes("c1", "c2")
    await fabrica.editar(inicio_seg=45.0)
    await fabrica.b.gerar_bruto()
    assert (await _aviso(fabrica))["sem_registro"] is True
    await fabrica.editar(inicio_seg=46.0)
    assert await _aviso(fabrica) is None


@pytest.mark.asyncio
async def test_salvar_regioes_antes_do_bruto_juntado_nao_e_conferir(bancada):  # noqa: F811
    await bancada.gerar_bruto()
    await bancada.gerar_bruto("c2")
    await bancada.marcar(comp(40, 60))
    await _perder_o_registro(bancada)
    await CorteService.juntar_cortes("c1", "c2")
    await bancada.marcar(comp(41, 60))
    await bancada.gerar_bruto()
    assert ler_aviso_das_regioes((await bancada.corte()).layout_na_live)["sem_registro"] is True


@pytest.mark.asyncio
async def test_regioes_de_uma_tela_de_duas_trocas_atras(bancada):  # noqa: F811
    await bancada.gerar_bruto()
    await bancada.marcar(comp(40, 60))
    visto = (await bancada.corte()).arquivo_clip_path
    await _perder_o_registro(bancada)
    await _trocar(bancada, (1010, 1020))
    await _trocar(bancada, (1010, 1020), (1022, 1024))
    await bancada.editar(layout_youtube={"regioes": [comp(41, 60)], "bruto_das_regioes": visto})
    assert ler_aviso_das_regioes((await bancada.corte()).layout_na_live)["sem_registro"] is True
    await bancada.editar(layout_youtube={"regioes": [], "bruto_das_regioes": visto})
    assert ler_aviso_das_regioes((await bancada.corte()).layout_na_live) is None


@pytest.mark.asyncio
async def test_o_corte_antigo_por_ultimo(fabrica):  # noqa: F811
    """A dúvida é só do short do corte sem registro, e a duração do vídeo dele fica."""
    await fabrica.b.gerar_bruto("c1")
    await fabrica.marcar()
    pronto = {"status": "renderizado", "arquivo_short_path": "/storage/projetos/p1/s2.mp4"}
    await fabrica.marcar((40, 60), short_id="s2", corte_id="c2", **pronto)
    await _bruto_antigo_do_c2(fabrica.b)
    await CorteService.juntar_cortes("c1", "c2")
    await fabrica.b.gerar_bruto()
    assert await _aviso(fabrica) is None
    aviso = await _aviso(fabrica, "s2")
    assert (aviso["sem_registro"], aviso["video_sem_registro"]) == (True, True)
    assert shorts_do_bruto.duracao_do_video(await fabrica.short("s2")) == 20


@pytest.mark.asyncio
async def test_a_regiao_nova_de_uma_tela_atrasada_pede_para_conferir(bancada):  # noqa: F811
    """O corte não tinha região na troca; a primeira foi desenhada sobre o bruto antigo."""
    await bancada.gerar_bruto()
    visto = (await bancada.corte()).arquivo_clip_path
    await _perder_o_registro(bancada)
    await _trocar(bancada, (1010, 1020))
    await bancada.editar(layout_youtube={"regioes": [comp(40, 60)], "bruto_das_regioes": visto})
    assert ler_aviso_das_regioes((await bancada.corte()).layout_na_live)["sem_registro"] is True


@pytest.mark.asyncio
async def test_sem_duvida_a_tela_atrasada_nao_cria_uma(bancada):  # noqa: F811
    await bancada.gerar_bruto()
    visto = (await bancada.corte()).arquivo_clip_path
    await bancada.marcar(comp(40, 60))
    await _trocar(bancada, (1010, 1020))
    await _trocar(bancada, (1010, 1020), (1022, 1024))
    await bancada.editar(layout_youtube={"regioes": [comp(41, 60)], "bruto_das_regioes": visto})
    assert ler_aviso_das_regioes((await bancada.corte()).layout_na_live) is None


@pytest.mark.asyncio
async def test_remarcar_depois_de_duas_juncoes_nao_e_conferir(fabrica):  # noqa: F811
    async with fabrica.b.sessoes() as db:
        c3 = {"numero": 3, "titulo_proposto": "c3", "inicio_seg": 1200.0, "fim_seg": 1250.0}
        db.add(Corte(id="c3", projeto_id="p1", **c3))
        await db.commit()
    await fabrica.b.gerar_bruto("c2")
    await fabrica.b.gerar_bruto("c3")
    await fabrica.marcar()
    await _perder_o_registro(fabrica.b)
    await CorteService.juntar_cortes("c1", "c2")
    await CorteService.juntar_cortes("c1", "c3")
    await fabrica.editar(inicio_seg=45.0)
    await fabrica.b.gerar_bruto()
    assert (await _aviso(fabrica))["sem_registro"] is True
