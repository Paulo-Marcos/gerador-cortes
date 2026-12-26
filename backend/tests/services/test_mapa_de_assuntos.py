"""RN-75: o mapa de assuntos sai no fim da cadeia ou a pedido, e nunca é refeito sozinho."""

import asyncio
import json

import pytest
import pytest_asyncio
from app import database
from app.config import settings
from app.infrastructure import causa_da_falha, disjuntor_ia
from app.models import AssuntoDaLive, Corte, Projeto, Tema
from app.services import pedido_dos_assuntos
from sqlalchemy import func, select

from tests.services.assuntos_de_mentira import IasComMapa, live_pronta
from tests.services.cadeia_de_mentira import (
    Banco,
    cliente,
    criar_live,
    esperar,
    esperar_o_fundo,
    ligar_o_youtube,
)


@pytest.fixture
def ias(monkeypatch) -> IasComMapa:
    de_mentira = IasComMapa()
    de_mentira.ligar(monkeypatch)
    ligar_o_youtube(monkeypatch)
    pedido_dos_assuntos._falhas.clear()
    yield de_mentira
    de_mentira.soltar.set()
    de_mentira.soltar_o_mapa.set()


@pytest_asyncio.fixture
async def banco(tmp_path, monkeypatch):
    aberto = Banco(tmp_path / "projetos.db", monkeypatch)
    await aberto.abrir()
    yield aberto
    await aberto.fechar()


async def _mapa(http, projeto_id: str) -> dict:
    resposta = await http.get(f"/api/projetos/{projeto_id}/assuntos")
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


async def _cadeia(http, projeto_id: str) -> dict:
    return (await http.get(f"/api/projetos/{projeto_id}/cadeia")).json()


async def _pedir(http, projeto_id: str, status: int = 202) -> dict:
    resposta = await http.post(f"/api/projetos/{projeto_id}/assuntos")
    assert resposta.status_code == status, resposta.text
    return resposta.json()


async def _quantos_assuntos() -> int:
    async with database.AsyncSessionLocal() as db:
        return await db.scalar(select(func.count()).select_from(AssuntoDaLive))


# ─── no fim da cadeia ─────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_a_live_nova_ganha_o_mapa_sem_botao_depois_dos_trechos(banco, ias):
    vistos_no_mapa = []
    responder = ias.resposta_do_mapa
    ias.resposta_do_mapa = lambda *a: (vistos_no_mapa.append(len(ias.trechos())), responder(*a))[1]
    async with cliente() as http:
        live = await criar_live(http)
        await esperar_o_fundo()
        mapa, cadeia = await _mapa(http, live), await _cadeia(http, live)

    assert mapa["situacao"] == "pronto"
    assert [(a["titulo"], a["inicio_seg"], a["fim_seg"]) for a in mapa["assuntos"]] == [
        ("Abertura", 0, 336),
        ("O voto", 336, 900),
    ]
    assert ias.ias_do_mapa() == ["claude"], "uma chamada só"
    assert vistos_no_mapa == [3], "os trechos dos três cortes já tinham saído"
    assert "assuntos" not in cadeia
    assert not cadeia["pode_repetir"]


@pytest.mark.asyncio
async def test_a_falha_do_mapa_nao_toca_nos_cortes_e_o_repetir_refaz_so_ele(banco, ias):
    ias.sem_mapa = {"claude": "Sessão vencida", "gemini": "Sem cota"}
    async with cliente() as http:
        live = await criar_live(http)
        await esperar_o_fundo()
        cadeia, mapa = await _cadeia(http, live), await _mapa(http, live)
        cortes = await banco.cortes(live)
        assert {e["situacao"] for e in cadeia["etapas"]} == {"feita"}
        assert cadeia["assuntos"]["situacao"] == "falhou"
        assert "Claude: Sessão vencida" in cadeia["assuntos"]["motivo"]
        assert "Gemini: Sem cota" in cadeia["assuntos"]["motivo"]
        assert (cadeia["pode_repetir"], mapa["situacao"]) == (True, "falhou")
        assert len(cortes) == 3

        ias.sem_mapa = {}
        ias.chamadas.clear()
        assert (await http.post(f"/api/projetos/{live}/cadeia/repetir")).is_success
        await esperar_o_fundo()
        assert (await _mapa(http, live))["situacao"] == "pronto"
        assert not (await _cadeia(http, live))["pode_repetir"]

    assert ias.chamadas == [], "nem análise nem trechos outra vez"
    assert await banco.cortes(live) == cortes


@pytest.mark.asyncio
async def test_a_ia_que_falhou_na_analise_nao_e_chamada_para_o_mapa(banco, ias):
    ias.quebradas = {"claude": "Sessão vencida"}
    async with cliente() as http:
        live = await criar_live(http)
        await esperar_o_fundo()
        assert (await _mapa(http, live))["situacao"] == "pronto"
    assert ias.ias_do_mapa() == ["gemini"]


@pytest.mark.asyncio
async def test_com_o_claude_suspenso_o_gemini_faz_o_mapa_sem_esperar_o_retomar(banco, ias):
    """RN-52: os trechos são lote e esperam o "Retomar"; o mapa, que vem depois, não."""
    ias.segurar = ("gemini", "CORTE-C")
    async with cliente() as http:
        live = await criar_live(http)
        await esperar(lambda: ias.chamadas[-1:] == [("gemini", "CORTE-C")])
        disjuntor = disjuntor_ia._disjuntores.obter()["claude"]
        for _ in range(10):
            chamada = disjuntor_ia.nova_chamada("claude", etapa="teste")
            disjuntor.contar_falha(
                chamada, causa_da_falha.ErroDoCli("limite", causa=causa_da_falha.SEM_LOGIN)
            )
        ias.soltar.set()
        await esperar_o_fundo()
        assert (await _mapa(http, live))["situacao"] == "pronto"
    assert ias.ias_do_mapa() == ["gemini"]


@pytest.mark.asyncio
async def test_enquanto_a_cadeia_roda_o_editor_diz_que_o_mapa_esta_na_fila(banco, ias):
    ias.segurar = ("gemini", "analise")
    async with cliente() as http:
        live = await criar_live(http)
        await esperar(lambda: ("gemini", "analise") in ias.chamadas)
        assert (await _mapa(http, live))["situacao"] == "na_fila"
        ias.mapa_preso = True
        ias.soltar.set()
        await esperar(lambda: ias.pedidos_de_mapa)
        assert (await _mapa(http, live))["situacao"] == "gerando"
        assert (await _cadeia(http, live))["assuntos"]["situacao"] == "rodando"
        ias.soltar_o_mapa.set()
        await esperar_o_fundo()


@pytest.mark.asyncio
async def test_reanalisar_nao_toca_no_mapa(banco, ias):
    async with cliente() as http:
        live = await criar_live(http)
        await esperar_o_fundo()
        antes = await _mapa(http, live)
        assert (await http.post(f"/api/projetos/{live}/reanalisar")).is_success
        await esperar_o_fundo()
        assert await _mapa(http, live) == antes
    assert len(ias.pedidos_de_mapa) == 1


# ─── a pedido, no editor ──────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_a_live_antiga_nao_ganha_mapa_sozinha_e_ganha_a_pedido(banco, ias):
    await banco.gravar(live_pronta())
    async with cliente() as http:
        assert (await _mapa(http, "live-antiga"))["situacao"] == "sem_mapa"
        assert ias.pedidos_de_mapa == []
        await _pedir(http, "live-antiga")
        await esperar_o_fundo()
        assert (await _mapa(http, "live-antiga"))["situacao"] == "pronto"
    assert ias.chamadas == [], "o pedido do mapa não analisa a live"


@pytest.mark.asyncio
async def test_dois_pedidos_ao_mesmo_tempo_contam_como_um(banco, ias):
    await banco.gravar(live_pronta())
    ias.mapa_preso = True
    async with cliente() as http:
        await asyncio.gather(_pedir(http, "live-antiga"), _pedir(http, "live-antiga"))
        await esperar(lambda: ias.pedidos_de_mapa)
        await _pedir(http, "live-antiga")
        assert (await _mapa(http, "live-antiga"))["situacao"] == "gerando"
        ias.soltar_o_mapa.set()
        await esperar_o_fundo()
    assert len(ias.pedidos_de_mapa) == 1


@pytest.mark.asyncio
async def test_pedir_com_mapa_pronto_nao_o_apaga_nem_chama_a_ia(banco, ias):
    await banco.gravar(live_pronta())
    async with cliente() as http:
        await _pedir(http, "live-antiga")
        await esperar_o_fundo()
        antes = await _mapa(http, "live-antiga")
        ias.assuntos = [{"bloco": 0, "titulo": "Outro mapa"}]
        await _pedir(http, "live-antiga")
        await esperar_o_fundo()
        assert await _mapa(http, "live-antiga") == antes
    assert len(ias.pedidos_de_mapa) == 1


@pytest.mark.asyncio
async def test_o_pedido_que_falha_diz_o_motivo_e_tentar_de_novo_resolve(banco, ias):
    await banco.gravar(live_pronta())
    ias.assuntos = []
    async with cliente() as http:
        await _pedir(http, "live-antiga")
        await esperar_o_fundo()
        mapa = await _mapa(http, "live-antiga")
        assert mapa["situacao"] == "falhou"
        assert "não achou nenhum assunto" in mapa["motivo"]
        assert await _quantos_assuntos() == 0, "resposta recusada não deixa metade do mapa"

        ias.assuntos = [{"bloco": 0, "titulo": "Abertura"}]
        await _pedir(http, "live-antiga")
        await esperar_o_fundo()
        assert (await _mapa(http, "live-antiga"))["situacao"] == "pronto"


@pytest.mark.asyncio
async def test_o_pedido_do_editor_tira_o_aviso_da_cadeia(banco, ias):
    ias.sem_mapa = {"claude": "Sessão vencida", "gemini": "Sem cota"}
    async with cliente() as http:
        live = await criar_live(http)
        await esperar_o_fundo()
        ias.sem_mapa = {}
        await _pedir(http, live)
        await esperar_o_fundo()
        cadeia = await _cadeia(http, live)
    assert "assuntos" not in cadeia
    assert not cadeia["pode_repetir"]


@pytest.mark.asyncio
async def test_durante_a_cadeia_o_pedido_e_recusado(banco, ias):
    ias.segurar = ("claude", "analise")
    async with cliente() as http:
        live = await criar_live(http)
        await esperar(lambda: ias.chamadas)
        await _pedir(http, live, status=400)
        ias.soltar.set()
        await esperar_o_fundo()
    assert len(ias.pedidos_de_mapa) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("transcricao", [None, "[]"])
async def test_sem_transcricao_a_tela_nao_oferece_nada_e_o_pedido_e_recusado(
    banco, ias, transcricao
):
    await banco.gravar(live_pronta(transcricao_raw=transcricao))
    async with cliente() as http:
        assert (await _mapa(http, "live-antiga"))["situacao"] == "indisponivel"
        await _pedir(http, "live-antiga", status=400)
    assert ias.pedidos_de_mapa == []


@pytest.mark.asyncio
async def test_video_montado_nao_tem_mapa(banco, ias):
    await banco.gravar(live_pronta(montagem="{}"))
    async with cliente() as http:
        assert (await _mapa(http, "live-antiga"))["situacao"] == "indisponivel"
        await _pedir(http, "live-antiga", status=400)
    assert ias.pedidos_de_mapa == []


@pytest.mark.asyncio
async def test_live_que_nao_existe(banco, ias):
    async with cliente() as http:
        assert (await http.get("/api/projetos/nada/assuntos")).status_code == 404
        await _pedir(http, "nada", status=404)


# ─── o que se manda e o que se guarda ─────────────────────────────────────────


@pytest.mark.asyncio
async def test_o_tema_sugerido_usa_o_nome_que_o_canal_ja_tem(banco, ias):
    await banco.gravar(live_pronta(), Tema(id="t", nome="Votos", chave="votos"))
    async with cliente() as http:
        await _pedir(http, "live-antiga")
        await esperar_o_fundo()
        assuntos = (await _mapa(http, "live-antiga"))["assuntos"]
    assert "- Votos" in ias.pedidos_de_mapa[0][1]
    assert [a["tema_sugerido"] for a in assuntos] == ["", "Votos"]


@pytest.mark.asyncio
async def test_a_proposta_original_da_ia_fica_guardada_e_nada_nasce_confirmado(banco, ias):
    await banco.gravar(live_pronta())
    async with cliente() as http:
        await _pedir(http, "live-antiga")
        await esperar_o_fundo()
    async with database.AsyncSessionLocal() as db:
        consulta = select(AssuntoDaLive).order_by(AssuntoDaLive.inicio_seg)
        _, voto = (await db.scalars(consulta)).all()
    proposta = json.loads(voto.proposta)
    assert (voto.origem, voto.confirmado_em) == ("claude", None)
    assert (proposta["titulo"], proposta["inicio_seg"], proposta["tema"]) == (
        "O voto",
        336,
        "votos",
    )


@pytest.mark.asyncio
async def test_live_em_partes_leva_o_ultimo_assunto_e_a_ia_diz_que_continua(
    banco, ias, monkeypatch
):
    monkeypatch.setattr(settings, "claude_analise_max_chars_direto", 9_000)
    await banco.gravar(live_pronta())

    def por_parte(prompt, ultimo_bloco):
        if "terminou neste assunto" not in prompt:
            return {"assuntos": ias.assuntos, "ultimo_bloco": ultimo_bloco}
        return {"continua_o_anterior": True, "assuntos": [], "ultimo_bloco": ultimo_bloco}

    ias.resposta_do_mapa = por_parte
    async with cliente() as http:
        await _pedir(http, "live-antiga")
        await esperar_o_fundo()
        mapa = await _mapa(http, "live-antiga")

    assert len(ias.pedidos_de_mapa) >= 2
    assert '"O voto" (Por que votou.)' in ias.pedidos_de_mapa[1][1]
    assert [a["titulo"] for a in mapa["assuntos"]] == ["Abertura", "O voto"]
    assert mapa["assuntos"][-1]["fim_seg"] == 900


@pytest.mark.asyncio
async def test_a_live_removida_leva_o_mapa_e_a_resposta_que_chega_depois_nao_o_recria(banco, ias):
    await banco.gravar(live_pronta(), live_pronta("removida-no-meio"))
    async with cliente() as http:
        await _pedir(http, "live-antiga")
        await esperar_o_fundo()
        assert await _quantos_assuntos() == 2
        assert (await http.delete("/api/projetos/live-antiga")).is_success
        assert await _quantos_assuntos() == 0

        ias.mapa_preso = True
        await _pedir(http, "removida-no-meio")
        await esperar(lambda: len(ias.pedidos_de_mapa) == 2)
        assert (await http.delete("/api/projetos/removida-no-meio")).is_success
        ias.soltar_o_mapa.set()
        await esperar_o_fundo()
    assert await _quantos_assuntos() == 0


@pytest.mark.asyncio
async def test_o_mapa_nao_cria_corte_nem_muda_o_status_da_live(banco, ias):
    await banco.gravar(live_pronta())
    antes = (await banco.projeto("live-antiga")).status
    async with cliente() as http:
        await _pedir(http, "live-antiga")
        await esperar_o_fundo()
    async with database.AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count()).select_from(Corte)) == 0
        assert (await db.get(Projeto, "live-antiga")).status == antes
