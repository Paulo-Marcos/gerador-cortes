"""RN-90 em cada lugar que troca de IA: o serviço, o banco e o disjuntor são os de verdade; só
os CLIs das duas IAs são de mentira.

O mecanismo tem os testes dele (`test_troca_de_ia.py`). Aqui, um caso por ponto de uso: tirar a
troca de um deles reprova o caso dele.
"""

from __future__ import annotations

import asyncio
import json

import pytest
from app import database
from app.config import settings
from app.infrastructure import (
    antigravity_cli_client,
    causa_da_falha,
    claude_cli_client,
    disjuntor_ia,
)
from app.infrastructure.claude_cli_erros import ClaudeCliError, LimiteDoClaude
from app.models import AvaliacaoBruto, Corte, MetadadoCorte, MetadadoShort, Projeto, Short
from app.services import (
    avaliacao_bruto,
    capa_tiktok,
    depois_da_analise,
    metadados,
    novidades,
    post_do_render,
    refazer_capitulos,
    shorts,
)
from app.services.canal import ia_por_etapa, troca_de_ia
from app.services.cenas_remotion import CenasRemotionService
from app.services.corte import CorteService
from app.services.metadados import MetadadosService
from sqlalchemy import select

from tests.services.cadeia_de_mentira import cliente, esperar_o_fundo
from tests.services.test_ia_por_etapa_na_cadeia import _colar_a_url, banco, ias  # noqa: F401

_FRASE = "a gente votou favorável e eu vou explicar por que isso importa agora"
_DESCRICAO = "Corpo\n\n00:00 Um\n00:30 Dois\n01:20 Três"
_CAPITULOS = [{"ponto": p, "titulo": t} for p, t in ((1, "Abre"), (4, "Meio"), (9, "Fim"))]
_ARTE = "Editorial illustration of a frog holding a coin, hard light, centered. No text."
_METADADOS = {"sinopse": "Escrito pela outra", "hashtags": ["x"], "chapters": []}
_CENAS = {"cenas": [{"tipo": "hook", "inicio": 2, "fim": 6, "texto": "olha isso"}]}


class Clis:
    """Os dois CLIs: o Claude está no limite, e o Gemini responde o que o caso combinar."""

    def __init__(self) -> None:
        self.chamadas: list[str] = []
        self.falhas: dict[str, Exception] = {
            "claude": LimiteDoClaude(
                "You've hit your limit", causa=causa_da_falha.LIMITE_DA_ASSINATURA
            )
        }
        self.resposta: dict | str = {}

    def responder(self, ia: str) -> str:
        self.chamadas.append(ia)
        if falha := self.falhas.get(ia):
            raise falha
        return self.resposta if isinstance(self.resposta, str) else json.dumps(self.resposta)


@pytest.fixture
def clis(banco, ias, monkeypatch):  # noqa: F811
    falsos = Clis()
    monkeypatch.setattr(
        claude_cli_client, "_run_sync", lambda *_a, **_k: {"result": falsos.responder("claude")}
    )
    monkeypatch.setattr(
        antigravity_cli_client,
        "_run_sync",
        lambda *_a, **_k: {"status": "SUCCESS", "response": falsos.responder("gemini")},
    )
    # O que vem depois do prompt da thumbnail (imagem e capa do TikTok) tem outro dono.
    monkeypatch.setattr(metadados, "pedir_sozinho", _nada)
    monkeypatch.setattr(MetadadosService, "_encadear_prompt_da_capa_tiktok", staticmethod(_nada))
    troca_de_ia.dispensar_avisos()
    yield falsos
    troca_de_ia.dispensar_avisos()


async def _nada(*_a, **_k) -> None:
    return None


async def _um_corte(banco, *ids: str) -> None:  # noqa: F811
    fala = [{"start": float(s), "end": s + 4.0, "texto": _FRASE} for s in range(0, 100, 5)]
    na_live = [{**f, "start": f["start"] + 1000, "end": f["end"] + 1000} for f in fala]
    await banco.gravar(
        Projeto(id="p1", youtube_url="http://x", transcricao_raw=json.dumps(na_live))
    )
    for numero, corte_id in enumerate(ids or ("c1",), 1):
        await banco.gravar(
            Corte(
                id=corte_id,
                projeto_id="p1",
                numero=numero,
                titulo_proposto="O erro dos juros",
                tema_central="Economia",
                inicio_seg=1000.0,
                fim_seg=1100.0,
                transcricao_corte=json.dumps(na_live),
                transcricao_final=json.dumps(fala),
            ),
            MetadadoCorte(
                id=f"m-{corte_id}",
                corte_id=corte_id,
                descricao_youtube=_DESCRICAO,
                prompt_thumbnail="sapo de terno, luz dura",
            ),
        )


async def _ler(consulta) -> list:
    async with database.AsyncSessionLocal() as db:
        return list(await db.scalars(consulta))


async def _nota() -> object:
    return [(a.nota, a.modelo.split("-")[0]) for a in await _ler(select(AvaliacaoBruto))]


async def _origens_dos_trechos() -> object:
    [desvios] = await _ler(select(Corte.desvios))
    return [d["origem"] for d in json.loads(desvios)]


async def _origem_das_cenas() -> object:
    [corte] = await _ler(select(Corte))
    return corte.cenas_origem


async def _linhas_dos_capitulos() -> object:
    [descricao] = await _ler(select(MetadadoCorte.descricao_youtube))
    return [linha for linha in descricao.splitlines() if linha[:2].isdigit()]


async def _comeco_da_descricao() -> object:
    [descricao] = await _ler(select(MetadadoCorte.descricao_youtube))
    return descricao.splitlines()[0]


def _ler_do_metadado(coluna):
    async def ler() -> object:
        return await _ler(select(coluna))

    return ler


async def _titulos_dos_shorts() -> object:
    return await _ler(select(Short.titulo_sugerido))


_ETAPAS = {
    "trechos": (
        CorteService.gerar_trechos_via_claude,
        {"desvios": [{"inicio_seg": 1020, "fim_seg": 1030, "descricao": "digressão"}]},
        _origens_dos_trechos,
        ["gemini"],
    ),
    "cenas": (CenasRemotionService._gerar_cenas, _CENAS, _origem_das_cenas, "gemini"),
    "metadados": (
        lambda corte_id: MetadadosService.gerar_metadados_via_claude(corte_id, substituir=True),
        _METADADOS,
        _comeco_da_descricao,
        "Escrito pela outra",
    ),
    "capítulos": (
        refazer_capitulos.refazer,
        {"chapters": _CAPITULOS},
        _linhas_dos_capitulos,
        ["00:00 Abre", "00:15 Meio", "00:40 Fim"],
    ),
    "prompt da thumbnail": (
        MetadadosService.gerar_prompt_thumbnail_via_claude,
        _ARTE,
        _ler_do_metadado(MetadadoCorte.prompt_thumbnail),
        [_ARTE],
    ),
    "nota do bruto": (
        avaliacao_bruto.avaliar_bruto_via_claude,
        {"nota": 4, "veredito": "coesa", "parecer": "flui"},
        _nota,
        [(4, "gemini")],
    ),
    "shorts": (
        shorts.sugerir_shorts,
        {"shorts": [{"titulo": "Da outra", "inicio": "00:10", "fim": "00:50", "score": 9}]},
        _titulos_dos_shorts,
        ["Da outra"],
    ),
    "arte do TikTok": (
        capa_tiktok.gerar_prompt_da_arte,
        _ARTE,
        _ler_do_metadado(MetadadoCorte.prompt_capa_tiktok),
        [_ARTE],
    ),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("etapa", list(_ETAPAS))
async def test_com_a_ia_da_etapa_no_limite_a_outra_faz_e_grava_uma_vez(banco, clis, etapa):  # noqa: F811
    gerar, resposta, ler, esperado = _ETAPAS[etapa]
    await _um_corte(banco)
    clis.resposta = resposta

    await gerar("c1")

    assert clis.chamadas == ["claude", "gemini"]
    assert await ler() == esperado


@pytest.mark.asyncio
async def test_a_etiqueta_da_capa_do_tiktok_vem_da_outra(banco, clis):  # noqa: F811
    await _um_corte(banco)
    clis.resposta = "selic"

    assert await capa_tiktok.sugerir_etiqueta("c1") == "SELIC"
    assert clis.chamadas == ["claude", "gemini"]


@pytest.mark.asyncio
async def test_o_conserto_dos_capitulos_pergunta_a_outra(banco, clis):  # noqa: F811
    """O conserto pede os lugares por conta própria, sem passar pelo "Refazer"."""
    await _um_corte(banco)
    clis.resposta = {
        "capitulos": [{"capitulo": n, "ponto": p} for n, p in ((1, 1), (2, 4), (3, 9))]
    }

    assert await refazer_capitulos.consertar("c1")

    assert clis.chamadas == ["claude", "gemini"]
    assert await _linhas_dos_capitulos() == ["00:00 Um", "00:15 Dois", "00:40 Três"]


@pytest.mark.asyncio
async def test_as_novidades_sao_traduzidas_pela_outra(clis, tmp_path, monkeypatch):
    (tmp_path / "changelog.d").mkdir()
    (tmp_path / "CHANGELOG.md").write_text(
        "# Changelog\n\n## [0.6.0] - 2026-10-07\n\n### Added\n- **Covers.** x (D-909).\n", "utf-8"
    )
    monkeypatch.setattr(novidades.channel_paths, "repo_root", lambda: tmp_path)
    monkeypatch.setattr(
        novidades.channel_paths, "settings_db_path", lambda: tmp_path / "settings.db"
    )
    chave = novidades.listar()[0].novidades[0].entrada.chave
    clis.resposta = {
        "traducoes": [{"chave": chave, "titulo": "Capas", "resumo": "x", "como_usar": "y"}]
    }

    assert await novidades.traduzir("0.6.0") == (1, 0)
    assert clis.chamadas == ["claude", "gemini"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("rota", "resposta"),
    [
        ("gerar-cenas", _CENAS),
        ("gerar-metadados", _METADADOS),
        ("gerar-prompt-thumbnail", _ARTE),
    ],
)
async def test_a_rota_diz_quem_atendeu(banco, clis, rota, resposta):  # noqa: F811
    await _um_corte(banco)
    clis.resposta = resposta

    async with cliente() as http:
        sozinha = await http.post(f"/api/claude/corte/c1/{rota}")

    assert sozinha.status_code == 200, sozinha.text
    assert (clis.chamadas, sozinha.json()["provider"]) == (["claude", "gemini"], "gemini")


@pytest.mark.asyncio
async def test_a_capa_do_tiktok_com_as_duas_fora_diz_os_dois_motivos(banco, clis):  # noqa: F811
    """O serviço embrulha a falha da IA num erro seu: só o motivo da segunda aparecia."""
    await _um_corte(banco)
    clis.falhas["gemini"] = causa_da_falha.ErroDoCli(
        "agy nao instalado", causa=causa_da_falha.CONFIGURACAO
    )

    async with cliente() as http:
        resposta = await http.post("/api/shorts/corte/c1/capa-tiktok/prompt")

    assert resposta.status_code == 502, resposta.text
    motivo = resposta.json()["detail"]
    assert "hit your limit" in motivo and "agy nao instalado" in motivo


async def _um_short(banco) -> None:  # noqa: F811
    await _um_corte(banco)
    await banco.gravar(
        Short(id="s1", corte_id="c1", numero=1, titulo_sugerido="Trecho manual #1", fim_seg=60.0),
        MetadadoShort(id="ms1", short_id="s1", descricao_youtube="Escrita pelo operador"),
    )


@pytest.mark.asyncio
async def test_o_texto_escrito_no_render_vem_da_outra_e_so_completa_o_que_falta(banco, clis):  # noqa: F811
    """RN-91 com a RN-90: a reserva também não passa por cima do que o operador escreveu."""
    await _um_short(banco)
    clis.resposta = {"titulo": "Da outra IA", "descricao": "Da outra também"}

    post_do_render.escrever_se_faltar("s1")
    await esperar_o_fundo()

    assert clis.chamadas == ["claude", "gemini"]
    post = await post_do_render.ler("s1")
    assert (post["titulo"], post["descricao"]) == ("Da outra IA", "Escrita pelo operador")


@pytest.mark.asyncio
async def test_o_post_pedido_no_botao_que_a_ia_nao_fez_diz_o_motivo(banco, clis):  # noqa: F811
    """Sem tratamento, a tela dizia "O app não conseguiu falar com o backend"."""
    await _um_short(banco)

    async with cliente() as http:
        resposta = await http.post("/api/shorts/s1/post/gerar", params={"provider": "claude"})

    assert resposta.status_code == 502, resposta.text
    assert "hit your limit" in resposta.json()["detail"]
    assert clis.chamadas == ["claude"]


# ─── os lotes de trechos: nenhum corte se perde ───────────────────────────────

_TRECHOS = _ETAPAS["trechos"][1]


@pytest.fixture
def sem_pausas(monkeypatch):
    monkeypatch.setattr(depois_da_analise, "FOLGA_ENTRE_CORTES_SEG", 0)
    monkeypatch.setattr(claude_cli_client, "_backoff", lambda _tentativa: 0.0)


async def _trechos_por_corte() -> dict[str, list[str]]:
    return {
        c.id: [d["origem"] for d in json.loads(c.desvios or "[]")]
        for c in await _ler(select(Corte).order_by(Corte.numero))
    }


@pytest.mark.asyncio
async def test_no_lote_depois_da_analise_a_outra_faz_os_trechos(banco, clis, sem_pausas):  # noqa: F811
    await _um_corte(banco, "c1", "c2")
    clis.resposta = _TRECHOS

    depois_da_analise.disparar_trechos_dos_cortes_novos("p1", ["c1", "c2"], "claude")
    await esperar_o_fundo()

    assert await _trechos_por_corte() == {"c1": ["gemini"], "c2": ["gemini"]}


@pytest.mark.asyncio
async def test_na_analise_da_live_a_outra_faz_os_trechos(banco, ias):  # noqa: F811
    """O Claude analisa e cai em seguida: os trechos dos cortes dele vão com o Gemini."""
    ia_por_etapa.definir({"analise": "claude"})
    responder = ias.responder

    def cai_depois_da_analise(ia, prompt):
        resposta = responder(ia, prompt)
        if ia == "claude" and "cortes" in resposta:
            ias.quebradas["claude"] = "Faça login"
        return resposta

    ias.responder = cai_depois_da_analise

    live, cadeia = await _colar_a_url()

    assert ias.trechos() == [
        (ia, corte) for corte in ("CORTE-A", "CORTE-B") for ia in ("claude", "gemini")
    ]
    assert {e["situacao"] for e in cadeia["etapas"]} == {"feita"}
    origens = [d["origem"] for c in (await banco.cortes(live)).values() for d in c["desvios"]]
    assert origens == ["gemini", "gemini"]


def _faltando_uma_falha_para_suspender(clis) -> None:
    clis.falhas["claude"] = ClaudeCliError("saiu com código 1", transient=True)
    for _ in range(settings.ia_falhas_seguidas_para_suspender - 1):
        disjuntor_ia.nova_chamada("claude").falhou(clis.falhas["claude"])
    assert not disjuntor_ia.esta_suspensa("claude")


@pytest.mark.asyncio
async def test_o_corte_da_falha_que_suspende_vai_com_a_outra(banco, clis, sem_pausas):  # noqa: F811
    """A nova tentativa é recusada pela suspensão, e a falha que sobe é a de antes dela."""
    await _um_corte(banco)
    clis.resposta = _TRECHOS
    _faltando_uma_falha_para_suspender(clis)

    depois_da_analise.disparar_trechos_dos_cortes_novos("p1", ["c1"], "claude")
    await esperar_o_fundo()

    assert clis.chamadas == ["claude", "gemini"]
    assert await _trechos_por_corte() == {"c1": ["gemini"]}
    assert "O Claude está suspenso" in troca_de_ia.avisos()[0]


@pytest.mark.asyncio
async def test_com_a_outra_tambem_fora_esse_corte_espera_o_retomar(banco, clis, sem_pausas):  # noqa: F811
    await _um_corte(banco)
    clis.resposta = _TRECHOS
    _faltando_uma_falha_para_suspender(clis)
    clis.falhas["gemini"] = causa_da_falha.ErroDoCli(
        "agy nao instalado", causa=causa_da_falha.CONFIGURACAO
    )

    depois_da_analise.disparar_trechos_dos_cortes_novos("p1", ["c1"], "claude")
    async with asyncio.timeout(30):
        while "gemini" not in clis.chamadas:
            await asyncio.sleep(0.01)
    await asyncio.sleep(0.2)
    assert clis.chamadas == ["claude", "gemini"]
    assert depois_da_analise._pendentes, "o lote segue aberto, à espera"

    del clis.falhas["claude"]
    disjuntor_ia.retomar("claude")
    await esperar_o_fundo()

    assert clis.chamadas == ["claude", "gemini", "claude"]
    assert await _trechos_por_corte() == {"c1": ["claude"]}


@pytest.mark.asyncio
async def test_a_falha_definitiva_que_suspende_nao_troca_mas_o_corte_seguinte_vai(
    banco,  # noqa: F811
    clis,
    sem_pausas,
):
    """Sem nova tentativa pendente, vale a regra de sempre: erro do modelo não troca."""
    await _um_corte(banco, "c1", "c2")
    clis.resposta = _TRECHOS
    _faltando_uma_falha_para_suspender(clis)
    clis.falhas["claude"] = ClaudeCliError("saiu com código 1")

    depois_da_analise.disparar_trechos_dos_cortes_novos("p1", ["c1", "c2"], "claude")
    await esperar_o_fundo()

    assert clis.chamadas == ["claude", "gemini"]
    assert await _trechos_por_corte() == {"c1": [], "c2": ["gemini"]}
