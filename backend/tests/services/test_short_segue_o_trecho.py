"""O short segue o trecho da live em que foi marcado, como a região de layout (RN-73).

A janela e as fatias do short são gravadas no tempo do bruto. Um trecho removido antes
delas encurtava o bruto seguinte, e o short passava a recortar outra fala, sem aviso.

A bancada é a do layout: banco e serviços de verdade, só o FFmpeg trocado. "O que o render
tira" sai das mesmas funções que montam o comando, e volta para a live pelos trechos do
bruto gerado.
"""

import asyncio
import json
from pathlib import Path

import pytest
import pytest_asyncio
from app.domain.short import segmentos_short
from app.domain.short.shorts import ResultadoSugestoes, SugestaoShort
from app.infrastructure import trechos_do_bruto
from app.models import Corte, PublicacaoShort, Short, ShortSnapshot
from app.services import (
    publicacao_destinos,
    shorts,
    shorts_do_bruto,
    shorts_progress,
    shorts_prontos,
    telemetria_shorts,
)
from app.services.corte import CorteService
from app.services.render import render_short
from sqlalchemy import select

from tests.services.test_layout_segue_o_trecho import bancada  # noqa: F401 — fixture

pytestmark = pytest.mark.asyncio


class Fabrica:
    """O short de 40 s a 60 s do corte da bancada (1040 a 1060 da live)."""

    def __init__(self, base):
        self.b = base

    async def marcar(self, *janelas, short_id="s1", corte_id="c1", **campos) -> None:
        janelas = janelas or ((40, 60),)
        async with self.b.sessoes() as db:
            fatias = [{"inicio_seg": i, "fim_seg": f} for i, f in janelas]
            db.add(
                Short(
                    id=short_id,
                    corte_id=corte_id,
                    numero=1,
                    inicio_seg=min(i for i, _ in janelas),
                    fim_seg=max(f for _, f in janelas),
                    segmentos=json.dumps(fatias if len(fatias) > 1 else []),
                    **campos,
                )
            )
            await db.commit()

    async def renderizado(self, *janelas) -> Path:
        video = self.b.projetos / "p1" / "short.mp4"
        video.write_bytes(b"o video de antes")
        relativo = "/storage/projetos/p1/short.mp4"
        await self.marcar(*janelas, status="renderizado", arquivo_short_path=relativo)
        return video

    async def short(self, short_id="s1") -> Short:
        async with self.b.sessoes() as db:
            return await db.get(Short, short_id)

    async def lido(self, short_id="s1") -> dict:
        lidos = {s["id"]: s for s in await shorts.listar_shorts("c1")}
        return lidos[short_id]

    async def editar(self, **campos) -> dict:
        async with self.b.sessoes() as db:
            # A bancada não mede o arquivo; sem isto as bordas seriam conferidas com o padrão.
            (await db.get(Corte, "c1")).duracao_clip_seg = 100.0
            await db.commit()
        return await shorts.atualizar_short("s1", shorts.AtualizarShortDTO(**campos))

    async def no_render(self, corte_id="c1") -> list[tuple[float, float]]:
        """Os intervalos da LIVE que o render recorta, na ordem em que tocam."""
        short = await self.short()
        corte = await self.b.corte(corte_id)
        bruto = self.b.projetos / "p1" / "cortes" / corte_id / Path(corte.arquivo_clip_path).name
        trechos = trechos_do_bruto.ler_trechos(bruto)
        saida = []
        for ini, fim in segmentos_short.para_ffmpeg(
            render_short._segmentos_que_cabem_no_bruto(short, corte),
            inicio_seg=short.inicio_seg,
            fim_seg=short.fim_seg,
        ):
            acumulado = 0.0
            for comeca, acaba in trechos:
                de, ate = max(ini, acumulado), min(fim, acumulado + acaba - comeca)
                if ate > de:
                    na_live = (
                        round(comeca + de - acumulado, 2),
                        round(comeca + ate - acumulado, 2),
                    )
                    saida.append(na_live)
                acumulado += acaba - comeca
        return saida


@pytest_asyncio.fixture
async def fabrica(bancada, monkeypatch):  # noqa: F811 — a fixture importada
    for modulo in (shorts, shorts_progress, shorts_prontos, publicacao_destinos, render_short):
        monkeypatch.setattr(modulo, "AsyncSessionLocal", bancada.sessoes)
    await bancada.gerar_bruto()
    return Fabrica(bancada)


@pytest.mark.parametrize(
    ("removido", "sai"),
    [
        ((1010, 1020), [(1040, 1060)]),
        ((1000, 1039), [(1040, 1060)]),
        ((1092, 1098), [(1040, 1060)]),
        ((1045, 1055), [(1040, 1045), (1055, 1060)]),
        ((1030, 1050), [(1050, 1060)]),
    ],
    ids=["antes", "quase tudo antes", "depois", "dentro", "o começo dele"],
)
async def test_remover_um_trecho_nao_troca_a_fala_do_short(fabrica, removido, sai):
    await fabrica.marcar()
    await fabrica.b.remover_trecho(removido)
    await fabrica.b.gerar_bruto()
    assert await fabrica.no_render() == sai


async def test_a_colagem_segue_fatia_a_fatia_na_ordem_do_operador(fabrica):
    await fabrica.marcar((80, 90), (40, 50))
    await fabrica.b.remover_trecho((1010, 1020))
    await fabrica.b.gerar_bruto()
    assert await fabrica.no_render() == [(1080, 1090), (1040, 1050)]
    lido = await fabrica.lido()
    assert (lido["inicio_seg"], lido["fim_seg"], lido["duracao_seg"]) == (30, 80, 20)


async def test_a_fatia_que_perdeu_o_trecho_sai_da_colagem_e_volta_com_ele(fabrica):
    await fabrica.marcar((80, 90), (40, 50))
    await fabrica.b.remover_trecho((1078, 1092))
    await fabrica.b.gerar_bruto()
    assert await fabrica.no_render() == [(1040, 1050)]
    assert (await fabrica.short()).segmentos == "[]"
    await fabrica.b.remover_trecho()
    await fabrica.b.gerar_bruto()
    assert await fabrica.no_render() == [(1080, 1090), (1040, 1050)]


@pytest.mark.parametrize("bordas", [{"inicio_seg": 985.0}, {"inicio_seg": 1015.0}])
async def test_mudar_o_inicio_do_corte(fabrica, bordas):
    await fabrica.marcar()
    await fabrica.b.editar(**bordas)
    await fabrica.b.gerar_bruto()
    assert await fabrica.no_render() == [(1040, 1060)]


async def test_regerar_muitas_vezes_nao_deriva(fabrica):
    await fabrica.marcar((40.13, 60.27))
    antes = await fabrica.short()
    for removido in ([], [(1010.111, 1012.777)], [(1003.3, 1009.9)], [], []):
        await fabrica.b.remover_trecho(*removido)
        await fabrica.b.gerar_bruto()
    depois = await fabrica.short()
    assert (depois.inicio_seg, depois.fim_seg) == (antes.inicio_seg, antes.fim_seg)


async def test_o_short_que_perdeu_tudo_fica_marcado_e_o_render_recusa(fabrica):
    await fabrica.marcar()
    await fabrica.b.remover_trecho((1035, 1065))
    await fabrica.b.gerar_bruto()
    lido = await fabrica.lido()
    assert lido["aviso_do_trecho"]["fora_do_corte"] is True
    assert lido["duracao_seg"] == 0
    with pytest.raises(ValueError, match="saiu do corte"):
        await render_short._montar_contexto("s1")

    await fabrica.b.remover_trecho()
    await fabrica.b.gerar_bruto()
    assert await fabrica.no_render() == [(1040, 1060)]
    assert (await fabrica.lido())["aviso_do_trecho"] is None


async def test_bruto_sem_registro_nao_converte_e_avisa(fabrica):
    corte = await fabrica.b.corte()
    bruto = fabrica.b.projetos / "p1" / "cortes" / "c1" / Path(corte.arquivo_clip_path).name
    trechos_do_bruto.arquivo_do_registro(bruto).unlink()
    async with fabrica.b.sessoes() as db:
        (await db.get(Corte, "c1")).layout_na_live = ""
        await db.commit()
    await fabrica.marcar()
    await fabrica.b.gerar_bruto()
    lido = await fabrica.lido()
    assert (lido["inicio_seg"], lido["aviso_do_trecho"]["sem_registro"]) == (40, True)
    editado = await fabrica.editar(inicio_seg=41.0)
    assert editado["aviso_do_trecho"] is None


# ─── O que já foi renderizado ou publicado ───────────────────────────────────


async def test_o_video_pronto_nao_e_tocado_e_avisa_que_tem_o_trecho_removido(fabrica):
    video = await fabrica.renderizado()
    await fabrica.b.remover_trecho((1045, 1055))
    await fabrica.b.gerar_bruto()
    short = await fabrica.short()
    assert video.read_bytes() == b"o video de antes"
    assert (short.status, short.arquivo_short_path) == (
        "renderizado",
        "/storage/projetos/p1/short.mp4",
    )
    assert (await fabrica.lido())["aviso_do_trecho"]["video_tem_removido"] is True
    pronto = (await shorts_prontos.listar_prontos())[0]
    assert pronto["aviso_do_trecho"]["video_tem_removido"] is True
    assert pronto["duracao_seg"] == 20, "a rede vê o vídeo pronto, e não a janela nova"

    await fabrica.b.remover_trecho()
    await fabrica.b.gerar_bruto()
    assert (await fabrica.lido())["aviso_do_trecho"] is None


async def test_remover_antes_do_short_pronto_nao_avisa(fabrica):
    await fabrica.renderizado()
    await fabrica.b.remover_trecho((1010, 1020))
    await fabrica.b.gerar_bruto()
    assert (await fabrica.lido())["aviso_do_trecho"] is None


async def test_renderizar_de_novo_tira_o_aviso(fabrica):
    await fabrica.renderizado()
    await fabrica.b.remover_trecho((1045, 1055))
    await fabrica.b.gerar_bruto()
    novo = render_short.ResultadoRender(Path("n.mp4"), "/n.mp4", "", 0, cortes=((40.0, 50.0),))
    await render_short._gravar_caminho("s1", novo, final=True)
    assert (await fabrica.lido())["aviso_do_trecho"] is None


async def test_o_publicado_segue_publicado(fabrica):
    await fabrica.renderizado()
    async with fabrica.b.sessoes() as db:
        db.add(
            PublicacaoShort(
                id="p", alvo_id="s1", plataforma="youtube_shorts", estado="publicado", url="u"
            )
        )
        await db.commit()
    await fabrica.b.remover_trecho((1045, 1055))
    await fabrica.b.gerar_bruto()
    async with fabrica.b.sessoes() as db:
        linhas = (await db.scalars(select(PublicacaoShort))).all()
    assert [(p.estado, p.url) for p in linhas] == [("publicado", "u")]


async def test_a_duracao_publicada_e_a_do_arquivo(fabrica, monkeypatch):
    async def medir(_arquivo):
        return 20.04

    monkeypatch.setattr(publicacao_destinos, "probe_duracao", medir)
    await fabrica.renderizado()
    await fabrica.b.remover_trecho((1045, 1055))
    await fabrica.b.gerar_bruto()
    contexto = await publicacao_destinos.montar_contexto("s1")
    assert contexto.duracao_seg == 20.04


# ─── Render e edição enquanto o bruto é trocado ──────────────────────────────


async def _renderizar(monkeypatch, render) -> list:
    """O render de fundo de verdade, só com o FFmpeg trocado; devolve o que falhou nele."""
    falhas = []

    async def trocado(short_id):
        try:
            await render(short_id)
        except Exception as erro:
            falhas.append(erro)
            raise

    monkeypatch.setattr(render_short, "renderizar_short", trocado)
    monkeypatch.setattr(render_short.conferencia_da_legenda, "pedir", lambda _ids: None)
    await render_short._renderizar_em_background("s1", final=True)
    return falhas


async def test_a_troca_espera_o_render_que_usa_o_bruto(fabrica, monkeypatch):
    await fabrica.marcar()
    antigo = (await fabrica.b.corte()).arquivo_clip_path
    arquivo = fabrica.b.projetos / "p1" / "cortes" / "c1" / Path(antigo).name
    comecou, terminar = asyncio.Event(), asyncio.Event()

    async def render(short_id):
        comecou.set()
        await terminar.wait()
        async with fabrica.b.sessoes() as db:  # o render grava no fim, com a troca à espera
            (await db.get(Short, short_id)).arquivo_previa_path = "/p.mp4"
            await db.commit()
        assert arquivo.is_file(), "o bruto em uso não some no meio do render"
        assert (await fabrica.short()).inicio_seg == 40

    em_curso = asyncio.create_task(_renderizar(monkeypatch, render))
    await comecou.wait()
    await fabrica.b.remover_trecho((1010, 1020))
    troca = asyncio.create_task(fabrica.b.gerar_bruto())
    await asyncio.sleep(0.3)
    assert not troca.done()
    assert (await fabrica.b.corte()).arquivo_clip_path == antigo

    vistos = []

    async def outro_render(_short_id):
        vistos.append((await fabrica.short()).inicio_seg)

    seguinte = asyncio.create_task(_renderizar(monkeypatch, outro_render))
    await asyncio.sleep(0.05)
    assert vistos == [], "quem chega durante a troca espera o bruto novo"
    terminar.set()
    falhas, _, _ = await asyncio.wait_for(asyncio.gather(em_curso, troca, seguinte), 10)
    assert falhas == []
    assert vistos == [30]


async def test_o_render_que_falha_ou_e_cancelado_solta_o_bruto(fabrica, monkeypatch):
    await fabrica.marcar()

    async def quebra(_short_id):
        raise RuntimeError("x")

    async def eterno(_short_id):
        await asyncio.Event().wait()

    assert len(await _renderizar(monkeypatch, quebra)) == 1
    parado = asyncio.create_task(_renderizar(monkeypatch, eterno))
    await asyncio.sleep(0.05)
    parado.cancel()
    with pytest.raises(asyncio.CancelledError):
        await parado
    await asyncio.wait_for(fabrica.b.gerar_bruto(), 10)


async def test_a_edicao_de_uma_tela_que_nao_viu_a_troca_e_levada_uma_vez(fabrica):
    await fabrica.marcar()
    visto = (await fabrica.lido())["bruto_da_janela"]
    await fabrica.b.remover_trecho((1010, 1020))
    await fabrica.b.gerar_bruto()
    await fabrica.editar(inicio_seg=45.0, bruto_da_janela=visto)
    assert await fabrica.no_render() == [(1045, 1060)]

    agora = (await fabrica.lido())["bruto_da_janela"]
    await fabrica.editar(inicio_seg=33.0, bruto_da_janela=agora)
    assert await fabrica.no_render() == [(1043, 1060)]
    fatias = [{"inicio_seg": 80, "fim_seg": 90}, {"inicio_seg": 40, "fim_seg": 50}]
    await fabrica.editar(segmentos=fatias, bruto_da_janela=visto)
    assert await fabrica.no_render() == [(1080, 1090), (1040, 1050)]


async def test_a_edicao_atrasada_sobre_trecho_removido_e_recusada(fabrica):
    await fabrica.marcar()
    visto = (await fabrica.lido())["bruto_da_janela"]
    await fabrica.b.remover_trecho((1010, 1030))
    await fabrica.b.gerar_bruto()
    with pytest.raises(ValueError, match="saiu do corte"):
        await fabrica.editar(inicio_seg=12.0, fim_seg=28.0, bruto_da_janela=visto)


async def test_a_tela_de_duas_trocas_atras_e_recusada(fabrica):
    await fabrica.marcar()
    await fabrica.b.gerar_bruto()
    visto = (await fabrica.lido())["bruto_da_janela"]
    for removido in ((1010, 1020), (1070, 1080)):
        await fabrica.b.remover_trecho(removido)
        await fabrica.b.gerar_bruto()
    with pytest.raises(ValueError, match="Recarregue"):
        await fabrica.editar(inicio_seg=45.0, bruto_da_janela=visto)
    with pytest.raises(ValueError, match="Recarregue"):
        await shorts.criar_manual("c1", inicio_seg=5, fim_seg=9, bruto_da_janela=visto)


async def test_o_trecho_marcado_a_mao_na_tela_atrasada_vai_para_o_bruto_novo(fabrica):
    visto = (await fabrica.b.corte()).arquivo_clip_path
    await fabrica.b.remover_trecho((1010, 1020))
    await fabrica.b.gerar_bruto()
    atrasado = await shorts.criar_manual("c1", inicio_seg=25, fim_seg=35, bruto_da_janela=visto)
    assert (atrasado["inicio_seg"], atrasado["fim_seg"]) == (15, 25)
    agora = (await fabrica.b.corte()).arquivo_clip_path
    novo = await shorts.criar_manual("c1", inicio_seg=25, fim_seg=35, bruto_da_janela=agora)
    assert (novo["inicio_seg"], novo["fim_seg"]) == (25, 35)


async def test_o_remarcado_vale_como_ficou(fabrica):
    await fabrica.marcar()
    await fabrica.b.remover_trecho((1010, 1020))
    await fabrica.b.gerar_bruto()
    await fabrica.editar(inicio_seg=50.0, fim_seg=60.0)
    await fabrica.b.remover_trecho()
    await fabrica.b.gerar_bruto()
    assert await fabrica.no_render() == [(1060, 1070)]


# ─── Sugestões, telemetria e junção ──────────────────────────────────────────


def _sugestao(inicio, fim):
    return ResultadoSugestoes([SugestaoShort("t", "g", inicio, fim, 8.0, "j")], [])


async def test_nao_repetir_compara_a_mesma_fala(fabrica):
    await fabrica.marcar()
    await fabrica.b.remover_trecho((1010, 1020))
    await fabrica.b.gerar_bruto()
    contexto = shorts.ContextoShorts("c1", "p1", "", "", 90.0, "")
    assert await shorts.registrar_sugestoes(contexto, _sugestao(32, 48)) == []
    assert len(await shorts.registrar_sugestoes(contexto, _sugestao(52, 70))) == 1


async def test_a_sugestao_pedida_antes_da_troca_vai_para_o_bruto_novo(fabrica):
    antigo = (await fabrica.b.corte()).arquivo_clip_path
    contexto = shorts.ContextoShorts("c1", "p1", "", "", 100.0, "")
    await fabrica.b.remover_trecho((1010, 1020))
    await fabrica.b.gerar_bruto()
    novo = (await shorts.registrar_sugestoes(contexto, _sugestao(40, 60), bruto=antigo))[0]
    assert (novo["inicio_seg"], novo["fim_seg"]) == (30, 50)


async def test_a_troca_do_bruto_nao_parece_mao_do_operador_na_telemetria(fabrica):
    contexto = shorts.ContextoShorts("c1", "p1", "", "", 100.0, "")
    novo = (await shorts.registrar_sugestoes(contexto, _sugestao(40, 60)))[0]
    await fabrica.b.remover_trecho((1010, 1020), (1045, 1050))
    await fabrica.b.gerar_bruto()

    async def linha():
        async with fabrica.b.sessoes() as db:
            return (await telemetria_shorts.do_projeto(db, "p1"))["shorts"][0]

    deltas = await linha()
    assert (deltas["delta_inicio_seg"], deltas["delta_fim_seg"]) == (0, 0)
    await shorts.atualizar_short(novo["id"], shorts.AtualizarShortDTO(fim_seg=50.0))
    assert (await linha())["delta_fim_seg"] == 5
    async with fabrica.b.sessoes() as db:
        proposta = (await db.scalars(select(ShortSnapshot))).one()
    assert (proposta.inicio_seg, proposta.fim_seg) == (40, 60), "a proposta não é reescrita"


async def test_juntar_com_o_primeiro_bruto_para_tras(fabrica):
    await fabrica.b.gerar_bruto("c2")
    await fabrica.marcar((10, 20), corte_id="c2")
    await fabrica.b.remover_trecho((1010, 1020))
    await CorteService.juntar_cortes("c1", "c2")
    await fabrica.b.gerar_bruto()
    assert await fabrica.no_render() == [(1130, 1140)]


async def test_regerar_igual_nao_mexe_na_data_do_short(fabrica):
    await fabrica.marcar()
    antes = (await fabrica.short()).atualizado_em
    await fabrica.b.gerar_bruto()
    assert (await fabrica.short()).atualizado_em == antes


async def test_bruto_que_falha_nao_mexe_no_short(fabrica, monkeypatch):
    from app.services import export

    async def falhar(*_a, **_k):
        return {"status": "erro", "mensagem": "x"}

    await fabrica.marcar()
    await fabrica.b.remover_trecho((1010, 1020))
    monkeypatch.setattr(export, "_renderizar_no_worker", falhar)
    assert (await export.ExportService.gerar_bruto_via_worker("c1"))["status"] == "erro"
    assert (await fabrica.short()).inicio_seg == 40


def test_o_json_estragado_vira_vazio():
    assert shorts_do_bruto.ler_aviso(Short(na_live="{")) is None
