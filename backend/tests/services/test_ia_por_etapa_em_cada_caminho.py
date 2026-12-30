"""RN-89 nos caminhos que resolvem a IA fora do service da geração: as rotas, a reanálise, o
intervalo, o "Reiniciar", o editor, o conserto de capítulos e o lote do ranking."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from app import database
from app.domain.corte.capitulos import Capitulo
from app.domain.projeto import cadeia_da_analise as dominio
from app.domain.projeto.cadeia_da_analise import PlanoDaCadeia
from app.infrastructure import antigravity_cli_client, disjuntor_ia
from app.models import Corte, Projeto, StatusProjeto
from app.services import (
    pedido_dos_assuntos,
    refazer_capitulos,
    registro_da_cadeia,
    sentimento_do_ranking,
)
from app.services.analise import AnaliseService
from app.services.canal import ia_por_etapa
from app.services.cenas_remotion import CenasRemotionService
from app.services.metadados import MetadadosService
from sqlalchemy import select

from tests.services.cadeia_de_mentira import cliente, esperar_o_fundo, falas
from tests.services.test_ia_por_etapa_na_cadeia import _colar_a_url, banco, ias  # noqa: F401


def _live(**campos) -> Projeto:
    return Projeto(
        **{
            "id": "live",
            "youtube_url": "https://www.youtube.com/watch?v=pVpYFXQS5Gk",
            "status": StatusProjeto.ANALISADO,
            "transcricao_raw": json.dumps(falas()),
            "duracao_segundos": 900,
            **campos,
        }
    )


@pytest.mark.asyncio
async def test_a_reanalise_usa_a_ia_da_etapa_e_da_baixa_nela(banco, ias):  # noqa: F811
    """O Gemini tinha falhado na cadeia: a reanálise por ele quita a pendência."""
    cadeia = dominio.nova_cadeia(PlanoDaCadeia())
    cadeia.concluir("claude")
    cadeia.falhar("gemini", "Sem cota")
    await banco.gravar(_live(cadeia_da_analise=dominio.gravar(cadeia)))
    ia_por_etapa.definir({"analise": "gemini"})

    await AnaliseService.analisar_transcricao("live")
    await esperar_o_fundo()

    assert ias.analises() == ["gemini"]
    depois = await registro_da_cadeia.ler_da_live("live")
    assert depois is not None and (depois.faltam, depois.falhas) == ([], {})


@pytest.mark.asyncio
async def test_o_conserto_dos_capitulos_pergunta_a_ia_dos_metadados(ias, monkeypatch):  # noqa: F811
    ia_por_etapa.definir({"metadados": "gemini"})
    perguntadas = []

    async def gerar(ia, *_a, **_k):
        perguntadas.append(ia)
        return {"capitulos": []}

    monkeypatch.setattr(refazer_capitulos, "gerar_json", gerar)
    monkeypatch.setattr(refazer_capitulos, "linhas_da_fala", lambda _pontos: "fala")
    monkeypatch.setattr(refazer_capitulos, "ler_lugares", lambda *_a: {})
    lido = SimpleNamespace(
        linhas=[Capitulo(0, "Abertura")],
        pontos=[SimpleNamespace(numero=1)],
        corte=SimpleNamespace(id="c1"),
    )

    await refazer_capitulos._perguntar_os_lugares(lido)

    assert perguntadas == ["gemini"]


@pytest.mark.asyncio
async def test_o_lote_do_ranking_para_na_primeira_recusa_da_ia_suspensa(ias, monkeypatch):  # noqa: F811
    """As lives que faltam ficam pendentes para a próxima vez, e a nota de antes não se perde."""
    ia_por_etapa.definir({"sentimento": "gemini"})
    chamadas = []

    async def suspensa(*_a, **_k):
        chamadas.append(1)
        raise disjuntor_ia.IaSuspensa("Gemini suspenso")

    async def comentarios(*_a, **_k):
        return [SimpleNamespace(texto="gostei muito", likes=3)]

    monkeypatch.setattr(antigravity_cli_client, "generate_json", suspensa)
    monkeypatch.setattr(sentimento_do_ranking, "buscar_top_comentarios", comentarios)
    lote = sentimento_do_ranking.LoteDeSentimentos()

    primeira = await lote.avaliar(["v0"], {}, {})
    resto = await lote.avaliar(["v1", "v2"], {}, {})

    assert lote.parou_no_limite
    assert all(nota.pendente for nota in (primeira | resto).values())
    assert len(chamadas) == 1


@pytest.mark.asyncio
async def test_os_trechos_da_analise_por_botao_seguem_a_escolha_deles(banco, ias):  # noqa: F811
    video = {"arquivo_video_path": "video.mkv"}
    await banco.gravar(_live(**video))
    ia_por_etapa.definir({"trechos": "gemini"})

    async with cliente() as http:
        resposta = await http.post("/api/claude/projeto/live/analisar?provider=claude")
        assert resposta.status_code == 200, resposta.text
        await esperar_o_fundo()

    assert ias.analises() == ["claude"]
    assert ias.trechos() and {ia for ia, _corte in ias.trechos()} == {"gemini"}


@pytest.mark.asyncio
async def test_gerar_assuntos_no_editor_comeca_pela_escolhida(banco, ias):  # noqa: F811
    await banco.gravar(_live())
    ia_por_etapa.definir({"assuntos": "gemini"})

    await pedido_dos_assuntos.pedir("live")
    await esperar_o_fundo()

    assert ias.mapas == ["gemini"]


def test_o_reiniciar_que_recomeca_a_cadeia_usa_a_escolha_do_canal(ias):  # noqa: F811
    ia_por_etapa.definir({"analise": "gemini", "trechos": "claude", "assuntos": "gemini"})
    projeto = Projeto(id="live", cadeia_da_analise="")

    registro_da_cadeia.retomar_a_cadeia(projeto)

    cadeia = dominio.ler(projeto.cadeia_da_analise)
    assert cadeia is not None and cadeia.faltam == ["gemini"]
    assert cadeia.plano == PlanoDaCadeia(("gemini",), "claude", ("gemini", "claude"))


def test_com_uma_ia_so_e_ela_falhando_os_trechos_ficam_pendentes():
    """Sem análise não há corte: dizer "feita" esconderia que falta tudo."""
    cadeia = dominio.nova_cadeia(PlanoDaCadeia(analise=("claude",)))
    cadeia.falhar("claude", "Sem cota")
    cadeia.falta_trechos = False

    assert cadeia.situacao(dominio.TRECHOS, rodando=False) == "pendente"


@pytest.mark.asyncio
async def test_no_intervalo_cada_trecho_guarda_a_ia_que_respondeu(banco, ias, monkeypatch):  # noqa: F811
    await banco.gravar(_live())
    ia_por_etapa.definir({"analise": "gemini"})
    responder = ias.responder

    def com_trecho(ia, prompt):
        resposta = responder(ia, prompt)
        for corte in resposta.get("cortes", []):
            meio = (corte["inicio_seg"] + corte["fim_seg"]) / 2
            corte["desvios"] = [{"inicio_seg": meio, "fim_seg": meio + 8, "descricao": "x"}]
        return resposta

    monkeypatch.setattr(ias, "responder", com_trecho)

    await AnaliseService.analisar_intervalo("live", 0, 800)

    async with database.AsyncSessionLocal() as db:
        gravados = [json.loads(d) for d in await db.scalars(select(Corte.desvios))]
    origens = {d["origem"] for desvios in gravados for d in desvios}
    assert origens == {"gemini"}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("rota", "etapa", "service", "metodo"),
    [
        ("projeto/live/analisar", "analise", AnaliseService, "analisar_via_claude"),
        ("corte/{corte}/gerar-cenas", "cenas", CenasRemotionService, "gerar_cenas_via_claude"),
        (
            "corte/{corte}/gerar-metadados",
            "metadados",
            MetadadosService,
            "gerar_metadados_via_claude",
        ),
        (
            "corte/{corte}/gerar-prompt-thumbnail",
            "thumbnail",
            MetadadosService,
            "gerar_prompt_thumbnail_via_claude",
        ),
    ],
)
async def test_cada_rota_sem_provider_usa_a_ia_da_sua_etapa(
    banco,  # noqa: F811
    ias,  # noqa: F811
    monkeypatch,
    rota,
    etapa,
    service,
    metodo,
):
    """Só a etapa da rota está no Gemini: perguntar por outra devolveria o Claude."""
    live, _cadeia = await _colar_a_url()
    async with database.AsyncSessionLocal() as db:
        corte = await db.scalar(select(Corte.id).where(Corte.projeto_id == live))
    ia_por_etapa.definir({etapa: "gemini"})
    recebidas = []

    async def gerar(_id, *, provider, **_k):
        recebidas.append(provider)
        return dict.fromkeys(
            ("total_cenas", "total_cortes", "pulados_existentes", "total_descartados", "ok"), 1
        )

    monkeypatch.setattr(service, metodo, staticmethod(gerar))
    endereco = "/api/claude/" + rota.replace("/live/", f"/{live}/").format(corte=corte)

    async with cliente() as http:
        resposta = await http.post(endereco)

    assert resposta.status_code == 200, resposta.text
    assert (recebidas, resposta.json()["provider"]) == (["gemini"], "gemini")
