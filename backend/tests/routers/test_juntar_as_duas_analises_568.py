"""RN-53 pela API: a segunda análise entra no corte da primeira (#568).

Banco de verdade, a rota da análise e a rota dos cortes; só a IA é falsa.
"""

from __future__ import annotations

import json
import sys

import pytest
import pytest_asyncio
from app import database
from app.database import get_db
from app.models import Base, Corte, CorteSnapshot, MetadadoCorte, Projeto, Short, StatusCorte
from app.routers import claude_ia as rota_ia
from app.routers import cortes as rota_cortes
from app.routers.errors import registrar_tratadores
from app.services import cenas_em_geracao, depois_da_analise, metadados_em_geracao
from app.services.analise import AnaliseService
from app.services.claude_ia import ClaudeIaService
from app.services.corte import CorteService
from app.services.export import ExportService
from app.services.riscados_do_corte import registrar_rodada
from app.services.telemetria_cortes import TelemetriaCortesService
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

MIN = 60.0
# Uma fala por minuto, na live inteira: a transcrição do corte mostra o intervalo que ele cobre.
_FALAS = [
    {
        "inicio": f"{m // 60:02d}:{m % 60:02d}:00.000",
        "fim": f"{m // 60:02d}:{m % 60:02d}:50.000",
        "texto": f"fala comprida do minuto {m} " + "palavra " * 60,
    }
    for m in range(90)
]


@pytest_asyncio.fixture
async def fabrica(monkeypatch):
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    f = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    original = database.AsyncSessionLocal
    for modulo in list(sys.modules.values()):
        if getattr(modulo, "AsyncSessionLocal", None) is original:
            monkeypatch.setattr(modulo, "AsyncSessionLocal", f)
    async with f() as db, db.begin():
        db.add(
            Projeto(
                id="p1", youtube_url="u", duracao_segundos=5400, transcricao_raw=json.dumps(_FALAS)
            )
        )
    yield f
    await engine.dispose()


@pytest.fixture
def trechos(monkeypatch) -> list:
    """Os cortes mandados à `trechos-expert` no fim de cada análise, por IA."""
    pedidos: list = []

    async def refazer(_projeto_id):
        return True

    monkeypatch.setattr(AnaliseService, "_refazer_transcricao", staticmethod(refazer))
    monkeypatch.setattr(
        depois_da_analise,
        "disparar_trechos_dos_cortes_novos",
        lambda _projeto, ids, provider: pedidos.append((provider, ids)),
    )
    return pedidos


@pytest.fixture
def cliente(fabrica, trechos, monkeypatch, tmp_path):
    monkeypatch.setattr("app.routers.cortes_helpers.projetos_dir", lambda: tmp_path)

    async def sessao():
        async with fabrica() as db:
            yield db

    app = FastAPI()
    app.include_router(rota_cortes.router, prefix="/api/cortes")
    app.include_router(rota_ia.router, prefix="/api/claude")
    app.dependency_overrides[get_db] = sessao
    registrar_tratadores(app)
    return TestClient(app)


@pytest.fixture
def analisar(cliente, monkeypatch):
    """Roda a análise com a IA devolvendo os cortes `(início, fim)` em minutos."""

    def _analisar(provider: str, *cortes: tuple[float, float], **extra) -> dict:
        async def gerar(_transcricao, _meta, provider="claude"):
            return {
                "cortes": [
                    {
                        "titulo_proposto": f"{provider} {inicio}",
                        "resumo": f"resumo do {provider}",
                        "inicio_seg": inicio * MIN,
                        "fim_seg": fim * MIN,
                        "inicio_hms": "",
                        "fim_hms": "",
                        "desvios": [],
                        **extra,
                    }
                    for inicio, fim in cortes
                ]
            }

        monkeypatch.setattr(ClaudeIaService, "gerar_cortes", staticmethod(gerar))
        resposta = cliente.post(f"/api/claude/projeto/p1/analisar?provider={provider}")
        assert resposta.status_code == 200, resposta.text
        return resposta.json()

    return _analisar


def _cortes(cliente) -> list[dict]:
    return sorted(cliente.get("/api/cortes/projeto/p1").json(), key=lambda c: c["numero"])


def _minutos(cortes: list[dict]) -> list[tuple[float, float]]:
    return [(c["inicio_seg"] / MIN, c["fim_seg"] / MIN) for c in cortes]


@pytest.mark.parametrize(("primeira", "segunda"), [("claude", "gemini"), ("gemini", "claude")])
def test_sobrepostos_viram_um_corte_com_as_duas_sugestoes(cliente, analisar, primeira, segunda):
    analisar(primeira, (10, 20))
    antes = _cortes(cliente)[0]
    resposta = analisar(segunda, (15, 24))

    assert (resposta["total_cortes"], resposta["juntados"]) == (0, 1)
    [corte] = _cortes(cliente)
    assert corte["id"] == antes["id"]
    assert _minutos([corte]) == [(10, 24)]
    assert corte["fim_hms"] == "00:24:00.000"
    assert corte["origem_analise"] == "claude+gemini"
    propostas = {primeira: (10, 20), segunda: (15, 24)}
    assert corte["sugestoes_ia"] == [
        {
            "modelo": ia,
            "inicio_seg": propostas[ia][0] * MIN,
            "fim_seg": propostas[ia][1] * MIN,
            "titulo": f"{ia} {propostas[ia][0]}",
        }
        for ia in ("claude", "gemini")
    ]


def test_o_mesmo_inicio_tambem_junta_em_vez_de_pular(cliente, analisar):
    """O caso da issue: Claude 10 min, Gemini 5 min. Antes, o segundo sumia sem deixar rastro."""
    analisar("claude", (10, 20))
    resposta = analisar("gemini", (10.2, 15))

    assert (resposta["juntados"], resposta["pulados_existentes"]) == (1, 0)
    [corte] = _cortes(cliente)
    assert _minutos([corte]) == [(10, 20)]
    assert len(corte["sugestoes_ia"]) == 2


def test_o_texto_do_corte_que_ja_existia_nao_muda(cliente, analisar):
    analisar("claude", (10, 20))
    analisar("gemini", (12, 25))
    [corte] = _cortes(cliente)
    assert (corte["titulo_proposto"], corte["resumo"]) == ("claude 10", "resumo do claude")


def test_encostar_por_segundos_deixa_dois_cortes(cliente, analisar):
    analisar("claude", (10, 20))
    resposta = analisar("gemini", (19.9, 30))
    assert (resposta["total_cortes"], resposta["juntados"]) == (1, 0)
    cortes = _cortes(cliente)
    assert _minutos(cortes) == [(10, 20), (19.9, 30)]
    assert [c["sugestoes_ia"] for c in cortes] == [[], []]


def test_o_mesmo_modelo_nao_se_junta(cliente, analisar):
    analisar("claude", (10, 20))
    assert analisar("claude", (15, 25))["juntados"] == 0
    assert _minutos(_cortes(cliente)) == [(10, 20), (15, 25)]


def test_o_corte_com_as_duas_ias_nao_cresce_de_novo(cliente, analisar):
    analisar("claude", (10, 20))
    analisar("gemini", (15, 25))
    analisar("claude", (20, 30))
    assert _minutos(_cortes(cliente)) == [(10, 25), (20, 30)]


def test_um_corte_longo_sobre_dois_junta_so_com_o_maior(cliente, analisar):
    analisar("claude", (0, 8), (8, 20))
    analisar("gemini", (4, 15))
    assert _minutos(_cortes(cliente)) == [(0, 8), (4, 20)]


def test_os_trechos_dos_dois_modelos_ficam(cliente, analisar):
    def trecho(inicio):
        return {"inicio_seg": inicio * MIN, "fim_seg": inicio * MIN + 9, "motivo": "pausa"}

    analisar("claude", (10, 20), desvios=[trecho(18)])
    analisar("gemini", (12, 25), desvios=[trecho(13)])
    [corte] = _cortes(cliente)
    assert [(d["inicio_seg"], d["origem"]) for d in corte["desvios"]] == [
        (13 * MIN, "gemini"),
        (18 * MIN, "claude"),
    ]


@pytest.mark.asyncio
async def test_os_trechos_que_a_ia_marcou_depois_da_analise_nao_impedem_juntar(
    cliente, analisar, fabrica
):
    """O caso normal: entre uma análise e a outra, a `trechos-expert` roda no corte."""
    analisar("claude", (10, 20), desvios=[{"inicio_seg": 700.1234, "fim_seg": 709.9876}])
    marca = {"inicio_seg": 800.1234, "fim_seg": 820.5678, "origem": "claude", "motivo": "x"}
    async with fabrica() as db, db.begin():
        corte = (await db.execute(select(Corte))).scalar_one()
        registrar_rodada(corte, [marca], [], "claude", {"desvios": [marca]})
    assert analisar("gemini", (15, 25))["juntados"] == 1
    [corte] = _cortes(cliente)
    assert [round(d["inicio_seg"]) for d in corte["desvios"]] == [700, 800]


def test_a_transcricao_acompanha_o_corte_que_cresceu(cliente, analisar):
    analisar("claude", (10, 20))
    analisar("gemini", (15, 25))
    texto = _cortes(cliente)[0]["transcricao_final_texto"]
    assert "do minuto 10 " in texto
    assert "do minuto 24 " in texto
    assert "do minuto 26 " not in texto


def test_so_o_corte_que_cresceu_volta_para_os_trechos(cliente, analisar, trechos):
    analisar("claude", (10, 20), (40, 50))
    id_cresce, id_igual = [c["id"] for c in _cortes(cliente)]
    trechos.clear()
    analisar("gemini", (15, 25), (42, 48))
    assert trechos == [("gemini", [id_cresce])]
    assert id_igual not in trechos[0][1]


def test_transcricao_que_falha_nao_perde_a_analise(cliente, analisar, monkeypatch):
    analisar("claude", (10, 20))

    async def falhar(_corte_id, db=None):
        raise RuntimeError("banco ocupado")

    monkeypatch.setattr(CorteService, "sincronizar_transcricao_corte", staticmethod(falhar))
    assert analisar("gemini", (15, 25), (40, 50))["total_cortes"] == 1
    assert _minutos(_cortes(cliente)) == [(10, 25), (40, 50)]


# ── o que o operador já mexeu ───────────────────────────────────────────────


def _colunas(**valores):
    async def aplicar(db: AsyncSession, corte: Corte) -> None:
        for nome, valor in valores.items():
            setattr(corte, nome, valor)

    return aplicar


async def _com_metadado(db: AsyncSession, corte: Corte) -> None:
    db.add(MetadadoCorte(id="m1", corte_id=corte.id, titulo_youtube="Título gerado"))


async def _com_short(db: AsyncSession, corte: Corte) -> None:
    db.add(Short(id="s1", corte_id=corte.id, numero=1))


@pytest.mark.parametrize("ordem", [("claude", "gemini"), ("gemini", "claude")])
@pytest.mark.parametrize(
    "mexer",
    [
        pytest.param(_colunas(status=StatusCorte.APROVADO), id="aprovado"),
        pytest.param(_colunas(status=StatusCorte.PROCESSADO), id="renderizado"),
        pytest.param(_colunas(status=StatusCorte.REJEITADO), id="riscado"),
        pytest.param(_colunas(arquivo_clip_path="bruto.mp4"), id="com bruto"),
        pytest.param(_colunas(titulo_proposto="Meu título"), id="titulo editado"),
        pytest.param(_colunas(fim_seg=19 * MIN), id="borda editada"),
        pytest.param(_colunas(cenas_remotion='[{"tipo": "titulo"}]'), id="com cenas"),
        pytest.param(_com_metadado, id="com texto gerado"),
        pytest.param(_com_short, id="com short"),
    ],
)
@pytest.mark.asyncio
async def test_corte_em_que_o_operador_mexeu_nao_muda(cliente, analisar, fabrica, mexer, ordem):
    analisar(ordem[0], (10, 20))
    async with fabrica() as db, db.begin():
        corte = (await db.execute(select(Corte))).scalar_one()
        await mexer(db, corte)
    antes = _cortes(cliente)[0]

    assert analisar(ordem[1], (15, 25))["juntados"] == 0

    depois = _cortes(cliente)
    assert len(depois) == 2
    assert next(c for c in depois if c["id"] == antes["id"]) == antes


@pytest.mark.parametrize("em_curso", ["bruto", "cenas", "metadados"])
def test_corte_com_geracao_em_curso_espera(cliente, analisar, monkeypatch, em_curso):
    """Quem lê as bordas agora vai gravar por elas daqui a minutos."""
    analisar("claude", (10, 20))
    [corte] = _cortes(cliente)
    if em_curso == "bruto":
        monkeypatch.setattr(ExportService, "get_tarefa_corte_status", lambda _id: "cortando")
        assert analisar("gemini", (15, 25))["juntados"] == 0
    else:
        marca = cenas_em_geracao if em_curso == "cenas" else metadados_em_geracao
        with marca.reservar_ou_recusar(corte["id"]):
            assert analisar("gemini", (15, 25))["juntados"] == 0
    assert _minutos(_cortes(cliente))[0] == (10, 20)


@pytest.mark.asyncio
async def test_corte_feito_na_mao_nao_se_junta(cliente, analisar, fabrica):
    async with fabrica() as db, db.begin():
        db.add(Corte(id="mao", projeto_id="p1", numero=1, inicio_seg=10 * MIN, fim_seg=20 * MIN))
    assert analisar("gemini", (15, 25))["juntados"] == 0


@pytest.mark.asyncio
async def test_a_telemetria_nao_credita_a_uniao_ao_operador(cliente, analisar, fabrica):
    analisar("claude", (10, 20))
    analisar("gemini", (15, 25))
    async with fabrica() as db:
        foto = (await db.execute(select(CorteSnapshot))).scalar_one()
        telemetria = await TelemetriaCortesService.telemetria_do_projeto("p1", db)
    assert (foto.inicio_seg, foto.fim_seg) == (10 * MIN, 25 * MIN)
    [diff] = telemetria["cortes"]
    assert diff["mudancas"] == []
    assert diff["origem_analise"] == "claude+gemini"
