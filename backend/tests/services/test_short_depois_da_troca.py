"""O que fica de uma troca do bruto para a outra, e as ligações do short com ela (RN-73).

O bruto de antes do registro dos trechos não diz de que fala o short saiu: essa dúvida só
acaba quando o operador remarca a janela, e a do vídeo pronto, quando ele é renderizado.
"""

import asyncio
from pathlib import Path

import pytest
from app.domain.short.janela_na_live import tem_removido
from app.infrastructure import trechos_do_bruto
from app.models import Corte, Short, ShortSnapshot
from app.services import (
    capa_short,
    enquadramento_shorts,
    publicacao_destinos,
    shorts,
    shorts_do_bruto,
    telemetria_shorts,
    uso_do_bruto,
)
from app.services.corte import CorteService
from app.services.regioes_do_bruto import ler_aviso as ler_aviso_das_regioes
from app.services.render import render_short
from sqlalchemy import select

from tests.services.test_layout_segue_o_trecho import bancada, comp  # noqa: F401 — fixture
from tests.services.test_short_segue_o_trecho import _sugestao, fabrica  # noqa: F401 — fixture


async def _perder_o_registro(b) -> None:
    """O bruto fica como os de antes da D-1027: sem dizer de que trechos saiu."""
    bruto = b.projetos / "p1" / "cortes" / "c1" / Path((await b.corte()).arquivo_clip_path).name
    trechos_do_bruto.arquivo_do_registro(bruto).unlink()
    async with b.sessoes() as db:
        (await db.get(Corte, "c1")).layout_na_live = ""
        await db.commit()


async def _trocar(b, *removidos) -> None:
    await b.remover_trecho(*removidos)
    await b.gerar_bruto()


async def _renderizado_de_novo(*cortes) -> None:
    novo = render_short.ResultadoRender(Path("n.mp4"), "/n.mp4", "", 0, cortes=cortes)
    await render_short._gravar_caminho("s1", novo, final=True)


# ─── Bruto sem registro: a dúvida não some sozinha ───────────────────────────


@pytest.mark.asyncio
async def test_o_pedido_de_conferir_fica_ate_o_operador_remarcar(fabrica):  # noqa: F811
    await fabrica.marcar()
    await _perder_o_registro(fabrica.b)
    for _ in range(3):
        await _trocar(fabrica.b, (1010, 1020))
        assert (await fabrica.lido())["aviso_do_trecho"]["sem_registro"] is True
    await fabrica.editar(inicio_seg=31.0)
    assert (await fabrica.lido())["aviso_do_trecho"] is None
    await fabrica.b.gerar_bruto()
    assert (await fabrica.lido())["aviso_do_trecho"] is None


@pytest.mark.asyncio
async def test_o_video_de_origem_desconhecida_avisa_ate_ser_renderizado(fabrica):  # noqa: F811
    await fabrica.renderizado()
    await _perder_o_registro(fabrica.b)
    await _trocar(fabrica.b, (1010, 1020))
    await _trocar(fabrica.b, (1010, 1020), (1040, 1049))
    assert (await fabrica.lido())["aviso_do_trecho"]["video_sem_registro"] is True

    await fabrica.editar(inicio_seg=31.0)
    aviso = (await fabrica.lido())["aviso_do_trecho"]
    assert (aviso["sem_registro"], aviso["video_sem_registro"]) == (False, True)
    await fabrica.b.gerar_bruto()
    assert (await fabrica.lido())["aviso_do_trecho"]["video_sem_registro"] is True

    await _renderizado_de_novo((31.0, 41.0))
    assert (await fabrica.lido())["aviso_do_trecho"] is None


@pytest.mark.asyncio
async def test_a_regiao_de_layout_tambem_segue_pedindo_para_conferir(bancada):  # noqa: F811
    await bancada.gerar_bruto()
    await bancada.marcar(comp(40, 60))
    await _perder_o_registro(bancada)
    for _ in range(3):
        await _trocar(bancada, (1010, 1020))
        aviso = ler_aviso_das_regioes((await bancada.corte()).layout_na_live)
        assert aviso["sem_registro"] is True
    await bancada.marcar(comp(30, 50))
    await bancada.gerar_bruto()
    assert ler_aviso_das_regioes((await bancada.corte()).layout_na_live) is None


@pytest.mark.asyncio
async def test_a_duvida_sobrevive_a_juncao(fabrica):  # noqa: F811
    await fabrica.b.gerar_bruto("c2")
    await fabrica.marcar()
    await fabrica.b.marcar(comp(40, 60))
    await _perder_o_registro(fabrica.b)
    await _trocar(fabrica.b, (1010, 1020))
    await CorteService.juntar_cortes("c1", "c2")
    await fabrica.b.gerar_bruto()
    aviso = ler_aviso_das_regioes((await fabrica.b.corte()).layout_na_live)
    assert aviso["sem_registro"] is True
    assert (await fabrica.lido())["aviso_do_trecho"]["sem_registro"] is True


@pytest.mark.asyncio
async def test_juntar_supondo_os_trechos_pede_para_conferir(fabrica):  # noqa: F811
    """Sem registro, a junção supõe os trechos de hoje, e uma remoção pendente a desmente."""
    await fabrica.b.gerar_bruto("c2")
    await fabrica.renderizado()
    await fabrica.marcar((10, 20), short_id="s2", corte_id="c2")
    await fabrica.b.marcar(comp(40, 60))
    await _perder_o_registro(fabrica.b)
    await fabrica.b.remover_trecho((1010, 1020))
    await CorteService.juntar_cortes("c1", "c2")
    await fabrica.b.gerar_bruto()
    aviso = (await fabrica.lido())["aviso_do_trecho"]
    assert (aviso["sem_registro"], aviso["video_sem_registro"]) == (True, True)
    assert (await fabrica.lido("s2"))["aviso_do_trecho"] is None, "o do outro corte se conhece"
    regioes = ler_aviso_das_regioes((await fabrica.b.corte()).layout_na_live)
    assert regioes["sem_registro"] is True


@pytest.mark.asyncio
async def test_a_suposicao_atravessa_a_segunda_juncao(fabrica):  # noqa: F811
    await fabrica.b.gerar_bruto("c2")
    async with fabrica.b.sessoes() as db:
        c3 = {"numero": 3, "titulo_proposto": "c3", "inicio_seg": 1200.0, "fim_seg": 1250.0}
        db.add(Corte(id="c3", projeto_id="p1", **c3))
        await db.commit()
    await fabrica.b.gerar_bruto("c3")
    await fabrica.marcar()
    await _perder_o_registro(fabrica.b)
    await CorteService.juntar_cortes("c1", "c2")
    await CorteService.juntar_cortes("c1", "c3")
    await fabrica.b.gerar_bruto()
    assert (await fabrica.lido())["aviso_do_trecho"]["sem_registro"] is True


@pytest.mark.asyncio
async def test_remarcar_depois_de_juntar_nao_tira_a_duvida_do_video(fabrica):  # noqa: F811
    await fabrica.b.gerar_bruto("c2")
    await fabrica.renderizado()
    await _perder_o_registro(fabrica.b)
    await CorteService.juntar_cortes("c1", "c2")
    await fabrica.editar(inicio_seg=42.0)
    await fabrica.b.gerar_bruto()
    assert (await fabrica.lido())["aviso_do_trecho"]["video_sem_registro"] is True


@pytest.mark.asyncio
async def test_salvar_regioes_em_tela_atrasada_nao_apaga_a_duvida(bancada):  # noqa: F811
    await bancada.gerar_bruto()
    await bancada.marcar(comp(40, 60))
    visto = (await bancada.corte()).arquivo_clip_path
    await _perder_o_registro(bancada)
    await _trocar(bancada, (1010, 1020))
    atrasada = {"regioes": [comp(41, 60)], "bruto_das_regioes": visto}
    await bancada.editar(layout_youtube=atrasada)
    aviso = ler_aviso_das_regioes((await bancada.corte()).layout_na_live)
    assert aviso["sem_registro"] is True
    await bancada.marcar(comp(31, 50))
    assert ler_aviso_das_regioes((await bancada.corte()).layout_na_live) is None


@pytest.mark.asyncio
async def test_remarcar_antes_da_troca_nao_encurta_o_video(fabrica):  # noqa: F811
    await fabrica.renderizado()
    await _perder_o_registro(fabrica.b)
    await fabrica.editar(inicio_seg=55.0)
    assert (await fabrica.lido())["aviso_do_trecho"] is None, "nada foi trocado ainda"
    assert shorts_do_bruto.duracao_do_video(await fabrica.short()) == 20
    await fabrica.b.gerar_bruto()
    assert shorts_do_bruto.duracao_do_video(await fabrica.short()) == 20


@pytest.mark.asyncio
async def test_marcar_em_tela_atrasada_sem_registro_pede_para_recarregar(fabrica):  # noqa: F811
    await fabrica.marcar()
    visto = (await fabrica.b.corte()).arquivo_clip_path
    await _perder_o_registro(fabrica.b)
    await _trocar(fabrica.b, (1010, 1020))
    with pytest.raises(ValueError, match="Recarregue"):
        await shorts.criar_manual("c1", inicio_seg=5, fim_seg=9, bruto_da_janela=visto)
    with pytest.raises(ValueError, match="Recarregue"):
        await fabrica.editar(inicio_seg=45.0, bruto_da_janela=visto)


# ─── O vídeo pronto ──────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_o_video_novo_volta_a_avisar_quando_o_trecho_dele_sai(fabrica):  # noqa: F811
    await fabrica.renderizado()
    await _trocar(fabrica.b, (1045, 1055))
    await _renderizado_de_novo((40.0, 50.0))  # 1040 a 1045 e 1055 a 1060
    await fabrica.b.gerar_bruto()
    assert (await fabrica.lido())["aviso_do_trecho"] is None
    await _trocar(fabrica.b, (1045, 1058))
    assert (await fabrica.lido())["aviso_do_trecho"]["video_tem_removido"] is True


@pytest.mark.asyncio
async def test_remarcar_a_janela_nao_muda_o_que_o_video_mostra(fabrica):  # noqa: F811
    await fabrica.renderizado()
    await fabrica.editar(inicio_seg=70.0, fim_seg=80.0)
    await _trocar(fabrica.b, (1045, 1055))
    assert (await fabrica.lido())["aviso_do_trecho"]["video_tem_removido"] is True


@pytest.mark.asyncio
async def test_a_capa_alcanca_o_video_inteiro(fabrica, monkeypatch):  # noqa: F811
    tirados = []

    async def tirar(_video, _destino, instante):
        tirados.append(instante)

    monkeypatch.setattr(capa_short, "AsyncSessionLocal", fabrica.b.sessoes)
    monkeypatch.setattr(capa_short, "_extrair_frame", tirar)
    await fabrica.renderizado()
    for removido in ((1045, 1055), (1035, 1065)):
        await _trocar(fabrica.b, removido)
        assert (await capa_short.obter("s1"))["duracao_seg"] == 20
        await capa_short.gerar("s1", 18.0)
    assert tirados == [18.0, 18.0]


@pytest.mark.asyncio
async def test_sem_medir_o_arquivo_publica_a_duracao_anotada(fabrica, monkeypatch):  # noqa: F811
    async def sem_medida(_arquivo):
        return None

    monkeypatch.setattr(publicacao_destinos, "probe_duracao", sem_medida)
    await fabrica.renderizado()
    await _trocar(fabrica.b, (1045, 1055))
    assert (await publicacao_destinos.montar_contexto("s1")).duracao_seg == 20


def test_um_ajuste_de_borda_nao_e_fala_removida():
    assert not tem_removido([(40.0, 60.0)], [(0.0, 45.0), (45.2, 100.0)])
    assert tem_removido([(40.0, 60.0)], [(0.0, 45.0), (45.4, 100.0)])


# ─── O short que perdeu tudo ─────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_o_que_perdeu_tudo_fica_onde_a_regua_o_mostra(fabrica, monkeypatch):  # noqa: F811
    monkeypatch.setattr(enquadramento_shorts, "AsyncSessionLocal", fabrica.b.sessoes)
    contexto = shorts.ContextoShorts("c1", "p1", "", "", 100.0, "")
    novo = (await shorts.registrar_sugestoes(contexto, _sugestao(40, 60)))[0]
    await _trocar(fabrica.b, (1035, 1065))
    short = await fabrica.short(novo["id"])
    assert (short.inicio_seg, short.fim_seg) == (35, 35)
    with pytest.raises(ValueError, match="saiu do corte"):
        await enquadramento_shorts.enquadrar_pelo_rosto(novo["id"])
    async with fabrica.b.sessoes() as db:
        linha = (await telemetria_shorts.do_projeto(db, "p1"))["shorts"][0]
    assert (linha["delta_inicio_seg"], linha["delta_fim_seg"]) == (0, 0)


# ─── Proposta antiga, sugestão da IA e colagem ───────────────────────────────


@pytest.mark.asyncio
async def test_a_proposta_de_antes_da_coluna_e_presa_na_primeira_troca(fabrica):  # noqa: F811
    contexto = shorts.ContextoShorts("c1", "p1", "", "", 100.0, "")
    await shorts.registrar_sugestoes(contexto, _sugestao(40, 60))
    async with fabrica.b.sessoes() as db:
        (await db.scalars(select(ShortSnapshot))).one().na_live = ""
        await db.commit()
    await _trocar(fabrica.b, (1010, 1020))
    async with fabrica.b.sessoes() as db:
        linha = (await telemetria_shorts.do_projeto(db, "p1"))["shorts"][0]
    assert (linha["delta_inicio_seg"], linha["delta_fim_seg"]) == (0, 0)


@pytest.mark.asyncio
async def test_a_sugestao_de_duas_trocas_atras_e_descartada(fabrica):  # noqa: F811
    lido_pela_ia = (await fabrica.b.corte()).arquivo_clip_path
    contexto = shorts.ContextoShorts("c1", "p1", "", "", 100.0, "")
    for removido in ((1010, 1020), (1070, 1080)):
        await _trocar(fabrica.b, removido)
    resultado = _sugestao(40, 60)
    assert await shorts.registrar_sugestoes(contexto, resultado, bruto=lido_pela_ia) == []


@pytest.mark.asyncio
async def test_nao_repetir_olha_as_fatias_e_nao_o_vao_da_colagem(fabrica):  # noqa: F811
    await fabrica.marcar((20, 30), (70, 80))
    contexto = shorts.ContextoShorts("c1", "p1", "", "", 100.0, "")
    assert await shorts.registrar_sugestoes(contexto, _sugestao(71, 79)) == []
    assert len(await shorts.registrar_sugestoes(contexto, _sugestao(35, 65))) == 1


# ─── O que chega no meio da troca ────────────────────────────────────────────


async def _editar(visto):
    dados = shorts.AtualizarShortDTO(inicio_seg=45.0, bruto_da_janela=visto)
    return await shorts.atualizar_short("s1", dados)


async def _criar(visto):
    return await shorts.criar_manual("c1", inicio_seg=45, fim_seg=60, bruto_da_janela=visto)


async def _sugerir(visto):
    contexto = shorts.ContextoShorts("c1", "p1", "", "", 100.0, "")
    return (await shorts.registrar_sugestoes(contexto, _sugestao(45, 60), bruto=visto))[0]


@pytest.mark.asyncio
@pytest.mark.parametrize("chegar", [_editar, _criar, _sugerir])
async def test_o_que_chega_no_meio_da_troca_espera_e_vai_para_o_novo(fabrica, chegar):  # noqa: F811
    if chegar is _editar:
        await fabrica.marcar()
    async with fabrica.b.sessoes() as db:
        corte = await db.get(Corte, "c1")
        corte.duracao_clip_seg = 100.0
        await db.commit()
        visto = corte.arquivo_clip_path
        novo = fabrica.b.projetos / "p1" / "cortes" / "c1" / "clip_raw_9.mkv"
        partes = [(1000.0, 1010.0), (1020.0, 1100.0)]
        async with uso_do_bruto.troca_do_bruto(db, corte, novo, partes):
            corte.arquivo_clip_path = "cortes/c1/clip_raw_9.mkv"
            await db.flush()
            chegando = asyncio.create_task(chegar(visto))
            await asyncio.sleep(0.3)
            assert not chegando.done()
            await db.commit()
    gravado = await asyncio.wait_for(chegando, 10)
    async with fabrica.b.sessoes() as db:
        short = await db.get(Short, gravado["id"])
    assert (short.inicio_seg, short.fim_seg) == (35, 50)
