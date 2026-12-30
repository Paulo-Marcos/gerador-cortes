"""RN-89: qual IA atende cada etapa, por canal.

O pedido: o Gemini em toda etapa que usa IA, inclusive as automáticas, e o padrão de cada
uma escolhido na tela. O padrão de fábrica repete o que o app fazia antes, e só
`ia_por_etapa.escolher` transforma um pedido sem IA em uma: nenhuma assinatura do backend
volta a escrever "claude" como padrão.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest
from app.domain.compartilhado.erros import PedidoInvalido
from app.domain.compartilhado.ia_por_etapa import (
    AS_DUAS,
    CLAUDE,
    GEMINI,
    PADRAO,
    QUEM_PROPOS,
    Etapa,
    completar,
    opcoes_de,
    so_o_que_difere,
)
from app.infrastructure import modelos_ia_store
from app.routers import editorial_skills as router_das_skills
from app.routers import errors
from app.services import (
    analise,
    avaliacao_bruto,
    capa_short,
    capa_tiktok,
    cenas_remotion,
    corte,
    metadados,
    metadados_short,
    padroes_thumbnail,
    refazer_capitulos,
    shorts,
    trechos_com_legenda,
)
from app.services.canal import ia_por_etapa, modelos_ia
from fastapi import FastAPI
from fastapi.testclient import TestClient

_APP = Path(__file__).resolve().parents[1] / "app"
_CANAL = "canal-teste"
_DE_UMA_IA = [e for e in Etapa if PADRAO[e] == CLAUDE]


@pytest.fixture(autouse=True)
def canal(tmp_path: Path, monkeypatch) -> Path:
    """Um canal vazio, com o banco de configuração numa pasta do teste."""
    raiz = tmp_path / _CANAL
    raiz.mkdir()
    monkeypatch.setattr(
        ia_por_etapa.channel_paths, "settings_db_path", lambda: tmp_path / "settings.db"
    )
    monkeypatch.setattr(ia_por_etapa.channel_paths, "active_channel_root", lambda: raiz)
    return tmp_path / "settings.db"


# ─── o padrão de fábrica é o de sempre ────────────────────────────────────────


def test_sem_configurar_nada_o_app_segue_como_antes():
    ias = ia_por_etapa.ler()

    assert ias.da_analise == ("claude", "gemini")
    assert ias.fixa_dos_trechos is None, "os trechos seguem a IA que propôs o corte"
    assert ias.dos_assuntos == ("claude", "gemini")
    assert {ias.da(etapa) for etapa in Etapa} == {"claude"}


def test_so_a_analise_e_os_trechos_tem_uma_terceira_opcao():
    assert opcoes_de(Etapa.ANALISE) == (AS_DUAS, CLAUDE, GEMINI)
    assert opcoes_de(Etapa.TRECHOS) == (QUEM_PROPOS, CLAUDE, GEMINI)
    assert {opcoes_de(e) for e in _DE_UMA_IA} == {(CLAUDE, GEMINI)}


# ─── a escolha ────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("etapa", list(Etapa))
def test_toda_etapa_aceita_o_gemini(etapa: Etapa):
    ia_por_etapa.definir({etapa: GEMINI})

    assert ia_por_etapa.escolher(etapa) == "gemini"
    assert {ia_por_etapa.escolher(outra) for outra in Etapa if outra != etapa} == {"claude"}


def test_o_clique_na_outra_ia_vence_a_da_etapa():
    ia_por_etapa.definir({Etapa.CENAS: GEMINI})

    assert ia_por_etapa.escolher(Etapa.CENAS, "claude") == "claude"


def test_os_assuntos_comecam_pela_escolhida_e_a_outra_fica_de_reserva():
    ia_por_etapa.definir({Etapa.ASSUNTOS: GEMINI})

    assert ia_por_etapa.ler().dos_assuntos == ("gemini", "claude")


# ─── o que fica gravado ───────────────────────────────────────────────────────


def test_so_se_grava_o_que_foge_do_padrao(canal: Path):
    ia_por_etapa.definir({Etapa.CENAS: GEMINI, Etapa.METADADOS: CLAUDE, Etapa.ANALISE: AS_DUAS})

    assert modelos_ia_store.ler(canal, _CANAL, "ia_por_etapa") == {"cenas": "gemini"}


def test_salvar_uma_etapa_nao_mexe_nas_outras_e_vazio_volta_ao_padrao(canal: Path):
    ia_por_etapa.definir({Etapa.CENAS: GEMINI, Etapa.GANCHO: GEMINI})
    ia_por_etapa.definir({Etapa.CENAS: ""})

    assert modelos_ia_store.ler(canal, _CANAL, "ia_por_etapa") == {"gancho": "gemini"}


def test_a_ia_da_etapa_e_o_modelo_da_faixa_nao_se_misturam():
    modelos_ia.definir_modelos({"claude_rapido": "modelo-x"})
    ia_por_etapa.definir({Etapa.CENAS: GEMINI})

    assert modelos_ia.ler_modelos().escolhas["claude_rapido"] == "modelo-x"
    assert ia_por_etapa.ler().da(Etapa.CENAS) == "gemini"


def test_o_gravado_que_nao_vale_mais_nao_conta():
    ias = completar({"cenas": "outra-ia", "etapa-que-saiu": "gemini", "gancho": 3})

    assert dict(ias.escolhas) == PADRAO
    assert so_o_que_difere({"cenas": "outra-ia", "etapa-que-saiu": "gemini"}) == {}


@pytest.mark.parametrize(
    "escolhas", [{"capa-imagem": "gemini"}, {"cenas": AS_DUAS}, {"analise": QUEM_PROPOS}]
)
def test_etapa_ou_ia_que_nao_existe_e_recusada_sem_gravar(canal: Path, escolhas):
    with pytest.raises(PedidoInvalido):
        ia_por_etapa.definir({"gancho": GEMINI, **escolhas})

    assert modelos_ia_store.ler(canal, _CANAL, "ia_por_etapa") == {}


# ─── a API da tela ────────────────────────────────────────────────────────────


@pytest.fixture
def http() -> TestClient:
    app = FastAPI()
    errors.registrar_tratadores(app)
    app.include_router(router_das_skills.router, prefix="/editorial-skills")
    return TestClient(app)


def test_a_tela_recebe_toda_etapa_com_nome_e_descricao(http):
    etapas = http.get("/editorial-skills/ias-por-etapa").json()["etapas"]

    assert sorted(e["key"] for e in etapas) == sorted(e.value for e in Etapa)
    assert all(e["rotulo"] and e["descricao"] and e["grupo"] for e in etapas)
    assert all(e["valor"] == e["padrao"] for e in etapas)


def test_salvar_pela_api_vale_na_leitura_seguinte(http):
    salvo = http.put("/editorial-skills/ias-por-etapa", json={"escolhas": {"cenas": "gemini"}})

    assert salvo.status_code == 200, salvo.text
    lido = {e["key"]: e for e in http.get("/editorial-skills/ias-por-etapa").json()["etapas"]}
    assert (lido["cenas"]["valor"], lido["cenas"]["ia_do_clique"]) == ("gemini", "gemini")
    assert (lido["analise"]["valor"], lido["analise"]["ia_do_clique"]) == ("as_duas", "claude")


def test_a_api_recusa_a_ia_que_a_etapa_nao_aceita(http):
    resposta = http.put("/editorial-skills/ias-por-etapa", json={"escolhas": {"cenas": "as_duas"}})

    assert resposta.status_code == 400


# ─── cada geração pergunta pela sua etapa ─────────────────────────────────────


class _Perguntou(BaseException):
    """Fora de `Exception`, para nenhum `except` do serviço o engolir."""


_GERACOES = {
    "analisar": (Etapa.ANALISE, lambda **k: analise.AnaliseService.analisar_via_claude("x", **k)),
    "trechos": (Etapa.TRECHOS, lambda **k: corte.CorteService.gerar_trechos_via_claude("x", **k)),
    "trechos de todos": (
        Etapa.TRECHOS,
        lambda **k: trechos_com_legenda.iniciar_trechos_de_todos(None, "x", **k),
    ),
    "nota do bruto": (
        Etapa.AVALIACAO_DO_BRUTO,
        lambda **k: avaliacao_bruto.avaliar_bruto_via_claude("x", **k),
    ),
    "cenas": (
        Etapa.CENAS,
        lambda **k: cenas_remotion.CenasRemotionService._gerar_cenas("x", **k),
    ),
    "metadados": (
        Etapa.METADADOS,
        lambda **k: metadados.MetadadosService.gerar_metadados_via_claude("x", **k),
    ),
    "capítulos": (Etapa.METADADOS, lambda **k: refazer_capitulos.refazer("x", **k)),
    "thumbnail": (
        Etapa.THUMBNAIL,
        lambda **k: metadados.MetadadosService.gerar_prompt_thumbnail_via_claude("x", **k),
    ),
    "etiqueta do TikTok": (Etapa.CAPA_TIKTOK, lambda **k: capa_tiktok.sugerir_etiqueta("x", **k)),
    "arte do TikTok": (Etapa.CAPA_TIKTOK, lambda **k: capa_tiktok.gerar_prompt_da_arte("x", **k)),
    "shorts": (Etapa.SHORTS, lambda **k: shorts.sugerir_shorts("x", **k)),
    "gancho": (Etapa.GANCHO, lambda **k: shorts.sugerir_ganchos("x", **k)),
    "post do short": (Etapa.POST_DO_SHORT, lambda **k: metadados_short.gerar_post("x", **k)),
    "capa do short": (Etapa.CAPA_DO_SHORT, lambda **k: capa_short.gerar_prompt("x", **k)),
    "padrões": (
        Etapa.PADROES_DE_THUMBNAIL,
        lambda **k: padroes_thumbnail.PadroesThumbnailService.analisar(**k),
    ),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("geracao", list(_GERACOES))
@pytest.mark.parametrize("pedida", [None, "gemini"])
async def test_sem_pedido_a_geracao_usa_a_ia_da_etapa_dela(monkeypatch, geracao, pedida):
    """É o que alcança os disparos automáticos: eles chamam o serviço sem dizer a IA."""
    etapa, gerar = _GERACOES[geracao]
    perguntas = []

    def escolher(etapa, pedida=None):
        perguntas.append((etapa, pedida))
        raise _Perguntou

    async def com_fala(*_a):
        return None

    monkeypatch.setattr(ia_por_etapa, "escolher", escolher)
    monkeypatch.setattr(trechos_com_legenda, "garantir_legenda_com_fala", com_fala)

    with pytest.raises(_Perguntou):
        await gerar(**({"provider": pedida} if pedida else {}))

    assert perguntas == [(etapa, pedida)]


# ─── portão: "claude" não volta a ser o padrão de ninguém ─────────────────────


def _padroes_com_ia(caminho: Path) -> list[int]:
    """As linhas em que uma função tem o nome de uma IA como valor padrão de argumento."""
    linhas = []
    for no in ast.walk(ast.parse(caminho.read_text(encoding="utf-8"))):
        if isinstance(no, ast.FunctionDef | ast.AsyncFunctionDef):
            nomes = [*no.args.posonlyargs, *no.args.args][-len(no.args.defaults) or None :]
            pares = [*zip(nomes, no.args.defaults, strict=False)]
            pares += zip(no.args.kwonlyargs, no.args.kw_defaults, strict=True)
            linhas += [
                padrao.lineno
                for nome, padrao in pares
                if isinstance(padrao, ast.Constant)
                and padrao.value in ("claude", "gemini")
                # `origem` diz de quem veio um JSON importado à mão, não quem vai gerar.
                and nome.arg != "origem"
            ]
    return linhas


def test_nenhuma_funcao_do_backend_escolhe_a_ia_por_conta_propria():
    fixas = [
        f"{caminho.relative_to(_APP).as_posix()}:{linha}"
        for caminho in _APP.rglob("*.py")
        for linha in _padroes_com_ia(caminho)
    ]

    assert not fixas, f"Use None e `ia_por_etapa.escolher(Etapa.X, provider)`: {fixas}"


def test_nenhuma_geracao_chama_uma_ia_pelo_nome():
    """Nem `gerar_json("claude", ...)`, nem o cliente de uma IA direto, sem passar pela porta."""
    pelo_nome = re.compile(
        r"(gerar_json|gerar_texto|gerador_para)\(\s*[\"'](claude|gemini)|"
        r"\b(claude|antigravity)_cli_client\.generate_"
    )
    fixas = [
        caminho.relative_to(_APP).as_posix()
        for caminho in (_APP / "services").rglob("*.py")
        if pelo_nome.search(caminho.read_text(encoding="utf-8"))
    ]

    assert not fixas, f"Peça à IA da etapa, por `gerador_para`: {fixas}"
