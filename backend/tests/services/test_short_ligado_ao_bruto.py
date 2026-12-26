"""As ligações do short com a troca do bruto (RN-73): rotas, IA, fila de Fires e render.

A regra tem o teste dela em `test_short_segue_o_trecho.py`. Aqui cada caminho de verdade
precisa passar por ela: ligação que some não quebra a regra, só deixa de usá-la.
"""

import json

import pytest
from app.domain.short.shorts import ResultadoSugestoes, SugestaoShort
from app.main import app
from app.models import Corte
from app.services import shorts, shorts_do_bruto, telemetria_shorts
from app.services.corte import AtualizarCorteDTO, CorteService
from app.services.render import render_short
from fastapi.testclient import TestClient

from tests.services.test_layout_segue_o_trecho import bancada  # noqa: F401 — fixture
from tests.services.test_render_short_d466 import (  # noqa: F401 — fixtures
    ambiente,
    bundles,
    jobs,
    palco_sem_remotion,
)
from tests.services.test_short_segue_o_trecho import fabrica  # noqa: F401 — fixture


@pytest.fixture
def pedidos(monkeypatch):
    recebidos = []

    async def atualizar(_short_id, dados):
        recebidos.append(dados.bruto_da_janela)
        raise ValueError("basta")

    async def criar(_corte_id, **campos):
        recebidos.append(campos["bruto_da_janela"])
        raise ValueError("basta")

    monkeypatch.setattr(shorts, "atualizar_short", atualizar)
    monkeypatch.setattr(shorts, "criar_manual", criar)
    return recebidos


def test_as_rotas_passam_o_bruto_em_que_a_tela_marcou(pedidos):
    cliente = TestClient(app)
    corpo = {"inicio_seg": 1, "fim_seg": 9, "bruto_da_janela": "a.mkv"}
    assert cliente.patch("/api/shorts/s1", json=corpo).status_code == 422
    assert cliente.post("/api/shorts/corte/c1", json=corpo).status_code == 422
    assert cliente.patch("/api/shorts/s1", json={"inicio_seg": 1}).status_code == 422
    assert pedidos == ["a.mkv", "a.mkv", None]


@pytest.mark.asyncio
async def test_o_bruto_trocado_enquanto_a_ia_pensa(fabrica, monkeypatch):  # noqa: F811
    async with fabrica.b.sessoes() as db:
        corte = await db.get(Corte, "c1")
        corte.transcricao_final = json.dumps([{"start": 0, "end": 100, "texto": "fala"}])
        corte.duracao_clip_seg = 100.0
        await db.commit()

    async def ia_demorada(*_a, **_k):
        await fabrica.b.remover_trecho((1010, 1020))
        await fabrica.b.gerar_bruto()
        proposta = {"titulo": "t", "gancho": "g", "justificativa": "j", "score": 8}
        return {"shorts": [{**proposta, "inicio": 40, "fim": 70}]}

    monkeypatch.setattr(shorts, "gerar_json", ia_demorada)
    novo = (await shorts.sugerir_shorts("c1"))["shorts"][0]
    assert (novo["inicio_seg"], novo["fim_seg"]) == (30, 60)


@pytest.mark.asyncio
async def test_a_fila_de_fires_diz_qual_bruto_a_tela_mostra(fabrica):  # noqa: F811
    async with fabrica.b.sessoes() as db:
        (await db.get(Corte, "c1")).is_fire = True
        await db.commit()
    fires = await shorts.listar_fires_com_bruto()
    assert [f["bruto"] for f in fires] == [(await fabrica.b.corte()).arquivo_clip_path]


@pytest.mark.asyncio
async def test_o_render_anota_o_que_recortou(ambiente, jobs):  # noqa: F811
    sessoes, _ = ambiente
    await render_short.renderizar_previa("s1")
    async with sessoes() as db:
        assert (await db.get(render_short.Short, "s1")).na_live == "", "a prévia não se publica"
    await render_short.renderizar_short("s1")
    async with sessoes() as db:
        short = await db.get(render_short.Short, "s1")
        short.inicio_seg = 40.0
        assert shorts_do_bruto.duracao_do_video(short) == 35, "a do vídeo, e não a da janela"


@pytest.mark.asyncio
async def test_juntar_guarda_a_fatia_que_estava_escondida(fabrica):  # noqa: F811
    await fabrica.b.gerar_bruto("c2")
    await fabrica.marcar((40, 50), (10, 20), corte_id="c2")  # 1160 a 1170 e 1130 a 1140
    async with fabrica.b.sessoes() as db:
        desvio = [{"inicio_seg": 1128, "fim_seg": 1142, "motivo": "x"}]
        await CorteService.atualizar(db, "c2", AtualizarCorteDTO(desvios=desvio))
    await fabrica.b.gerar_bruto("c2")
    await CorteService.juntar_cortes("c1", "c2")
    await fabrica.b.gerar_bruto()
    assert await fabrica.no_render() == [(1160, 1170)]
    await fabrica.b.remover_trecho()
    await fabrica.b.gerar_bruto()
    assert await fabrica.no_render() == [(1160, 1170), (1130, 1140)]


@pytest.mark.asyncio
async def test_juntar_nao_parece_mao_do_operador_na_telemetria(fabrica):  # noqa: F811
    await fabrica.b.gerar_bruto("c2")
    contexto = shorts.ContextoShorts("c2", "p1", "", "", 60.0, "")
    sugestao = SugestaoShort("t", "g", 10.0, 30.0, 8.0, "j")
    await shorts.registrar_sugestoes(contexto, ResultadoSugestoes([sugestao], []))
    await CorteService.juntar_cortes("c1", "c2")
    await fabrica.b.gerar_bruto()
    async with fabrica.b.sessoes() as db:
        linha = (await telemetria_shorts.do_projeto(db, "p1"))["shorts"][0]
    assert (linha["delta_inicio_seg"], linha["delta_fim_seg"]) == (0, 0)
