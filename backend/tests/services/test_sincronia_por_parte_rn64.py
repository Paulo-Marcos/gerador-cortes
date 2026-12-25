"""RN-64: a parte ajustada à mão do PATCH até o bruto, e o que a tela lê.

A live é a mesma dublê da D-1330 (webcam 733 ms atrasada de 92 a 132 min); as rotas
rodam contra um SQLite em memória. O ffmpeg é provado em
`tests/infrastructure/test_sincronia_por_parte_no_bruto_rn64`.
"""

import json
import sqlite3
import sys
import types
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from app import database
from app.infrastructure import trechos_do_bruto
from app.infrastructure.render.bruto_pipeline import RemendoDaWebcam
from app.infrastructure.render.imagem_adiantada import ImagemAdiantada
from app.models import Base, Corte, Projeto
from app.routers import export as export_router
from app.routers.cortes_helpers import _corte_to_dict
from app.services import corte as corte_module
from app.services import sincronia_da_live as da_live
from app.services import sincronia_por_parte as da_tela
from app.services.bruto_defasado import bruto_ficou_para_tras, sincronia_ficou_para_tras
from app.services.corte import AtualizarCorteDTO, CorteService
from app.services.sincronia_do_bruto import registrar_o_bruto
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from tests.services.test_sincronia_do_bruto_d1330 import WEBCAM, Live, _medida
from tests.test_schema_no_boot_d701 import _banco_antigo, _boot

TELA = (476, 112, 730, 446)
DENTRO, FORA = (6000.0, 6020.0), (600.0, 640.0)


def _parte(inicio, fim, atraso=500, alvo="imagem"):
    return {"inicio_seg": inicio, "fim_seg": fim, "atraso_ms": atraso, "alvo": alvo}


@pytest.fixture
def live(monkeypatch, tmp_path):
    def montar(partes, medida=None, ajuste=0):
        caso = Live(monkeypatch, tmp_path, medida or _medida())
        caso.corte.sincronia_por_parte = json.dumps(partes)
        caso.corte.audio_offset_ms = ajuste
        return caso

    return montar


# ─── o remendo que o bruto recebe ────────────────────────────────────────────


@pytest.mark.asyncio
async def test_a_parte_vence_no_intervalo_dela_e_a_automatica_segue_fora(live):
    remendo = await live([_parte(6005.0, 6010.0, 200)]).preparar(DENTRO, FORA)
    assert remendo.atrasos_ms == (733, 0)
    assert remendo.por_parte == (
        (
            ImagemAdiantada(6000.0, 6005.0, 733, WEBCAM),
            ImagemAdiantada(6005.0, 6010.0, 200, None),
            ImagemAdiantada(6010.0, 6020.0, 733, WEBCAM),
        ),
        None,
    )


@pytest.mark.asyncio
async def test_desligar_a_automatica_no_trecho_inteiro_deixa_como_na_live(live):
    remendo = await live([_parte(5520.0, 7920.0, 0, "webcam")]).preparar(DENTRO)
    assert remendo.por_parte == ((),)


@pytest.mark.asyncio
async def test_cada_alvo_mexe_no_seu_retangulo(live):
    partes = [_parte(601.0, 602.0, 100, "webcam"), _parte(603.0, 604.0, 100, "tela")]
    remendo = await live(partes).preparar(FORA)
    assert [p.caixa_px for p in remendo.por_parte[0]] == [WEBCAM, TELA]


@pytest.mark.asyncio
async def test_com_ajuste_inteiro_a_parte_vale_e_a_automatica_nao(live):
    caso = live([_parte(6005.0, 6010.0, 500)], ajuste=-120)
    remendo = await caso.preparar(DENTRO)
    assert remendo.atrasos_ms == (0,)
    assert remendo.por_parte == ((ImagemAdiantada(6005.0, 6010.0, 620, None),),)
    assert caso.janelas == 0


@pytest.mark.asyncio
async def test_a_medicao_que_falha_nao_leva_a_parte_junto(live, monkeypatch):
    caso = live([_parte(601.0, 605.0)], medida=_medida(versao=1))
    monkeypatch.setattr(da_live, "_medir", AsyncMock(side_effect=RuntimeError("cv2")))
    remendo = await caso.preparar(FORA)
    assert remendo.por_parte == ((ImagemAdiantada(601.0, 605.0, 500, None),),)


# ─── o bruto pronto que ficou para trás ──────────────────────────────────────


def _corte(partes=(), ajuste=0, inicio=100.0, fim=200.0):
    return types.SimpleNamespace(
        id="c1",
        projeto_id="p1",
        inicio_seg=inicio,
        fim_seg=fim,
        arranjo_blocos="[]",
        desvios="[]",
        audio_offset_ms=ajuste,
        sincronia_por_parte=json.dumps(list(partes)),
        arquivo_clip_path="clip_raw.mkv",
    )


TRECHOS = [(100.0, 200.0)]
SEM_CORRECAO = RemendoDaWebcam(WEBCAM, (0,))


def _bruto(tmp_path, corte, remendo=SEM_CORRECAO):
    bruto = tmp_path / "clip_raw.mkv"
    bruto.write_bytes(b"x")
    registrar_o_bruto(corte, bruto, TRECHOS, remendo)
    return bruto


def test_bruto_com_as_partes_de_hoje_nao_avisa(tmp_path):
    corte = _corte([_parte(120.0, 130.0)], ajuste=40)
    assert sincronia_ficou_para_tras(corte, _bruto(tmp_path, corte)) is False


@pytest.mark.parametrize(
    "depois",
    [
        _corte([_parte(120.0, 130.0)]),
        _corte([_parte(110.0, 115.0, 300)]),
        _corte([_parte(110.0, 115.0, alvo="webcam")]),
        _corte(),
        _corte([_parte(110.0, 115.0)], ajuste=40),
    ],
    ids=["borda", "valor", "alvo", "removida", "ajuste-inteiro"],
)
def test_qualquer_mudanca_na_sincronia_avisa(tmp_path, depois):
    bruto = _bruto(tmp_path, _corte([_parte(110.0, 115.0)]))
    assert sincronia_ficou_para_tras(depois, bruto) is True


def test_parte_fora_dos_trechos_do_bruto_nao_avisa(tmp_path):
    bruto = _bruto(tmp_path, _corte())
    assert sincronia_ficou_para_tras(_corte([_parte(300.0, 310.0)]), bruto) is False


def test_bruto_que_saiu_sem_a_correcao_pedida_avisa(tmp_path):
    corte = _corte([_parte(110.0, 115.0)])
    assert sincronia_ficou_para_tras(corte, _bruto(tmp_path, corte, None)) is True


def test_bruto_de_antes_da_regra_so_avisa_quando_ganha_parte(tmp_path):
    bruto = tmp_path / "clip_raw.mkv"
    trechos_do_bruto.gravar(bruto, TRECHOS)
    assert sincronia_ficou_para_tras(_corte(), bruto) is False
    assert sincronia_ficou_para_tras(_corte([_parte(110.0, 115.0)]), bruto) is True
    assert sincronia_ficou_para_tras(_corte(), tmp_path / "sem_registro.mkv") is False


@pytest.mark.asyncio
async def test_a_rota_de_status_diz_que_foi_a_sincronia(tmp_path, monkeypatch):
    bruto = _bruto(tmp_path, _corte())
    monkeypatch.setattr(export_router, "resolver_do_projeto", lambda *_a: bruto)
    corte, projeto = _corte([_parte(110.0, 115.0)]), types.SimpleNamespace(duracao_segundos=600)
    db = AsyncMock()
    db.get.side_effect = lambda modelo, _id: corte if modelo is Corte else projeto
    resposta = await export_router.status_corte("c1", db=db)
    assert resposta["bruto_defasado"] is True and resposta["sincronia_mudou"] is True
    # Os trechos são os mesmos: a pendência não pode dizer que eles mudaram.
    assert bruto_ficou_para_tras(corte, projeto, bruto) is False


# ─── gravar, dividir, juntar e ler (banco de verdade) ────────────────────────


@pytest_asyncio.fixture
async def banco(monkeypatch, tmp_path):
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    fabrica = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    original = database.AsyncSessionLocal
    for modulo in list(sys.modules.values()):
        if getattr(modulo, "AsyncSessionLocal", None) is original:
            monkeypatch.setattr(modulo, "AsyncSessionLocal", fabrica)
    monkeypatch.setattr(CorteService, "sincronizar_transcricao_corte", AsyncMock())
    monkeypatch.setattr(corte_module, "projetos_dir", lambda: tmp_path)
    monkeypatch.setattr(da_tela, "resolver_do_projeto", lambda *_a: tmp_path / "clip_raw.mkv")
    async with fabrica() as db:
        db.add(
            Projeto(
                id="p1",
                youtube_url="u",
                transcricao_raw="[]",
                duracao_segundos=9000,
                sincronia_da_live=json.dumps(_medida()),
            )
        )
        db.add(Corte(id="c1", projeto_id="p1", numero=1, inicio_seg=5500.0, fim_seg=5700.0))
        db.add(Corte(id="c2", projeto_id="p1", numero=2, inicio_seg=5700.0, fim_seg=5800.0))
        await db.commit()
    yield fabrica
    await engine.dispose()


async def _gravar(fabrica, corte_id, partes):
    async with fabrica() as db:
        dados = AtualizarCorteDTO(sincronia_por_parte=partes)
        return _corte_to_dict(await CorteService.atualizar(db, corte_id, dados))


async def _ler(fabrica, corte_id):
    async with fabrica() as db:
        return json.loads((await db.get(Corte, corte_id)).sincronia_por_parte)


@pytest.mark.asyncio
async def test_o_corte_novo_nasce_sem_partes_e_o_patch_grava_e_devolve(banco):
    assert await _ler(banco, "c1") == []
    partes = [_parte(5510.0, 5520.0)]
    assert (await _gravar(banco, "c1", partes))["sincronia_por_parte"] == partes
    assert await _ler(banco, "c1") == partes
    # PATCH de outro campo não mexe nas partes; lista vazia tira todas.
    async with banco() as db:
        await CorteService.atualizar(db, "c1", AtualizarCorteDTO(titulo_proposto="t"))
    assert await _ler(banco, "c1") == partes
    await _gravar(banco, "c1", [])
    assert await _ler(banco, "c1") == []


@pytest.mark.asyncio
async def test_dividir_leva_cada_parte_para_o_seu_lado(banco):
    await _gravar(banco, "c1", [_parte(5510.0, 5520.0), _parte(5590.0, 5610.0, -200)])
    _, novo = await CorteService.dividir_corte("c1", 5600.0)
    assert await _ler(banco, "c1") == [_parte(5510.0, 5520.0), _parte(5590.0, 5600.0, -200)]
    assert await _ler(banco, novo) == [_parte(5600.0, 5610.0, -200)]


@pytest.mark.asyncio
async def test_dividir_nao_deixa_uma_sobra_que_o_salvar_recusaria(banco):
    await _gravar(banco, "c1", [_parte(5590.0, 5600.2)])
    _, novo = await CorteService.dividir_corte("c1", 5600.0)
    assert await _ler(banco, "c1") == [_parte(5590.0, 5600.0)]
    assert await _ler(banco, novo) == []


@pytest.mark.asyncio
async def test_juntar_fica_com_as_partes_dos_dois(banco):
    await _gravar(banco, "c1", [_parte(5510.0, 5520.0)])
    # A que passa da borda do próprio corte para nela: o resto é do vizinho.
    await _gravar(banco, "c2", [_parte(5690.0, 5750.0, 300)])
    sobrevivente = await CorteService.juntar_cortes("c1", "c2")
    assert await _ler(banco, sobrevivente) == [
        _parte(5510.0, 5520.0),
        _parte(5700.0, 5750.0, 300),
    ]


@pytest.mark.asyncio
async def test_a_tela_ve_o_que_a_medida_achou_dentro_do_corte(banco):
    lido = await da_tela.obter_sincronia_do_corte("c1")
    assert lido["medida"] == "medida"
    tela, webcam = lido["automaticas"]
    # O corte começa 20 s antes do degrau; o meio do trecho está dentro, e o bruto o corrige.
    assert webcam == {
        "camada": "webcam",
        "inicio_seg": 5520.0,
        "fim_seg": 5700.0,
        "atraso_ms": 733,
        "trechos": [{"inicio_seg": 5500.0, "fim_seg": 5700.0}],
        "no_bruto": False,
    }
    # A tela é mostrada, e nunca corrigida sozinha.
    assert (tela["camada"], tela["atraso_ms"], tela["trechos"]) == ("tela", -183, [])
    assert set(lido["caixas"]) == {"webcam", "tela"}
    assert all(0 <= v <= 1 for caixa in lido["caixas"].values() for v in caixa.values())


@pytest.mark.asyncio
async def test_a_tela_sabe_quando_o_bruto_no_disco_ja_corrige(banco, tmp_path):
    corte = _corte(inicio=5500.0, fim=5700.0)
    async with banco() as db:
        (await db.get(Corte, "c1")).arquivo_clip_path = "clip_raw.mkv"
        await db.commit()
    bruto = tmp_path / "clip_raw.mkv"
    bruto.write_bytes(b"x")
    registrar_o_bruto(corte, bruto, [(5500.0, 5700.0)], RemendoDaWebcam(WEBCAM, (733,)))
    lido = await da_tela.obter_sincronia_do_corte("c1")
    assert [a["no_bruto"] for a in lido["automaticas"]] == [False, True]


@pytest.mark.asyncio
async def test_webcam_adiantada_no_zero_da_live_nao_se_diz_corrigida(live, banco, tmp_path):
    """Antes do zero não há imagem: o bruto sai como na live, e a tela tem de dizer isso."""
    medida = _medida(atraso_ms=-733)
    medida["camadas"]["webcam"]["degraus"][0]["inicio_seg"] = 0.0
    trechos = ((0.3, 50.0), (60.0, 100.0))
    caso = live([_parte(70.0, 80.0, 0)], medida=medida)
    remendo = await caso.preparar(*trechos)
    assert remendo.atrasos_ms == (0, -733)

    corte = _corte([_parte(70.0, 80.0, 0)], inicio=0.3, fim=100.0)
    bruto = tmp_path / "clip_raw.mkv"
    bruto.write_bytes(b"x")
    registrar_o_bruto(corte, bruto, list(trechos), remendo)
    assert trechos_do_bruto.ler_sincronia(bruto).webcam == [[60.0, 70.0], [80.0, 100.0]]

    async with banco() as db:
        (await db.get(Projeto, "p1")).sincronia_da_live = json.dumps(medida)
        corte = await db.get(Corte, "c1")
        corte.inicio_seg, corte.fim_seg = 0.3, 50.0
        await db.commit()
    lido = await da_tela.obter_sincronia_do_corte("c1")
    assert [a["trechos"] for a in lido["automaticas"] if a["camada"] == "webcam"] == [[]]


@pytest.mark.asyncio
async def test_live_sem_medida_nao_mede_ao_abrir_a_tela(banco):
    async with banco() as db:
        (await db.get(Projeto, "p1")).sincronia_da_live = None
        await db.commit()
    lido = await da_tela.obter_sincronia_do_corte("c1")
    assert (lido["medida"], lido["automaticas"]) == ("sem_medida", [])


# ─── o banco de antes da coluna ──────────────────────────────────────────────


def test_corte_de_antes_da_coluna_fica_sem_partes(tmp_path, monkeypatch):
    db = tmp_path / "antigo.db"
    _banco_antigo(db)
    with sqlite3.connect(db) as c:
        c.execute("ALTER TABLE cortes DROP COLUMN sincronia_por_parte")
    _boot(db, monkeypatch)
    with sqlite3.connect(db) as c:
        colunas = {r[1]: r[4] for r in c.execute("PRAGMA table_info(cortes)")}
    assert colunas["sincronia_por_parte"] == "'[]'"
