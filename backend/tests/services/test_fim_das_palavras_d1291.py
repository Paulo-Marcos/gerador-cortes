"""D-1291: o fim de cada palavra acompanha o começo para o tempo do corte.

A legenda do YouTube só diz quando cada palavra começa. A live transcrita no
computador (RN-49) diz também quando ela termina (`fim_seg`), e esse fim ficava
no tempo da live: num corte que começa aos 3600 s, a palavra dita aos 3 s "ia"
até 3603. A legenda do short saía com uma palavra por vez e a última parada até
o fim.

As palavras daqui passam pelo conversor real do faster-whisper (`_falas`) e pelo
JSON do banco, para o teste ver o mesmo formato que a produção grava.
"""

import json
from types import SimpleNamespace

import pytest
import pytest_asyncio
from app.infrastructure import asr_local
from app.models import Base, Corte, Projeto
from app.services import corte as corte_module
from app.services import legendas_short, transcricao_fiel
from app.services.corte import CorteService
from app.services.timeline_math import TimelineMath
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

_INICIO_DO_CORTE = 3600.0
# Tempo na live de cada palavra, com as pausas que o modelo mede.
_FALA = [
    (" a", 3603.0, 3603.12),
    (" gente", 3603.12, 3603.4),
    (" votou", 3603.4, 3603.78),
    (" favorável", 3603.9, 3604.5),
    (" e", 3604.62, 3604.7),
    (" explicou", 3604.7, 3605.2),
]


def _fala_do_computador(palavras=_FALA) -> list[dict]:
    """A transcrição como o faster-whisper a entrega e o banco a devolve."""
    segmento = SimpleNamespace(
        start=palavras[0][1],
        end=palavras[-1][2],
        text="".join(texto for texto, _, _ in palavras),
        words=[SimpleNamespace(word=t, start=i, end=f) for t, i, f in palavras],
    )
    return json.loads(json.dumps(asr_local._falas([segmento], 0.0, lambda _p: None)))


def _no_corte(transcricao: list[dict], *mantidos: tuple[float, float]) -> list[tuple]:
    """`(texto, início, fim)` de cada palavra depois de levada ao tempo do corte."""
    segmentos = [{"start": inicio, "end": fim} for inicio, fim in mantidos]
    final = TimelineMath.recalcular_transcricao(transcricao, segmentos)
    return [
        (p["texto"], p["inicio_seg"], p.get("fim_seg")) for item in final for p in item["palavras"]
    ]


# ─── sem trecho removido ─────────────────────────────────────────────────────


def test_o_fim_vai_para_o_tempo_do_corte_junto_com_o_inicio():
    palavras = _no_corte(_fala_do_computador(), (3600.0, 3660.0))

    assert palavras == [
        ("a", 3.0, 3.12),
        ("gente", 3.12, 3.4),
        ("votou", 3.4, 3.78),
        ("favorável", 3.9, 4.5),
        ("e", 4.62, 4.7),
        ("explicou", 4.7, 5.2),
    ]


# ─── encostando num trecho removido ──────────────────────────────────────────


def test_depois_do_trecho_removido_o_fim_desconta_o_que_saiu():
    # Sai "votou favorável", de 3603,40 a 3604,62: 1,22 s a menos dali em diante.
    palavras = _no_corte(_fala_do_computador(), (3600.0, 3603.4), (3604.62, 3660.0))

    assert palavras == [
        ("a", 3.0, 3.12),
        ("gente", 3.12, 3.4),
        ("e", 3.4, 3.48),
        ("explicou", 3.48, 3.98),
    ]


def test_a_palavra_que_entra_no_trecho_removido_termina_na_emenda():
    # O trecho começa no meio de "favorável": só o pedaço que toca aparece.
    palavras = _no_corte(_fala_do_computador(), (3600.0, 3604.2), (3604.62, 3660.0))

    assert palavras[3:5] == [("favorável", 3.9, 4.2), ("e", 4.2, 4.28)]


def test_a_palavra_que_atravessa_o_trecho_removido_termina_na_emenda():
    palavras = _no_corte(_fala_do_computador(), (3600.0, 3604.0), (3604.4, 3660.0))

    assert palavras[3] == ("favorável", 3.9, 4.0)


def test_a_primeira_palavra_do_trecho_removido_nao_sobra_na_emenda():
    """O trecho é encaixado no começo de uma palavra (`snap_desvios`), então ela
    começa exatamente onde o pedaço mantido acaba: nenhum som dela fica no corte.
    """
    textos = [p[0] for p in _no_corte(_fala_do_computador(), (3600.0, 3603.4), (3604.62, 3660.0))]

    assert "votou" not in textos


# ─── blocos fora da ordem da live (D-576) ────────────────────────────────────


def test_com_os_blocos_trocados_o_fim_fica_no_bloco_da_palavra():
    # O bloco de 3603,9 em diante toca primeiro; "a gente votou" vem 56,1 s depois.
    falas = _fala_do_computador(_FALA[:3]) + _fala_do_computador(_FALA[3:])

    palavras = _no_corte(falas, (3603.9, 3660.0), (3600.0, 3603.9))

    assert palavras == [
        ("favorável", 0.0, 0.6),
        ("e", 0.72, 0.8),
        ("explicou", 0.8, 1.3),
        ("a", 59.1, 59.22),
        ("gente", 59.22, 59.5),
        ("votou", 59.5, 59.88),
    ]


def test_a_palavra_na_divisa_de_dois_blocos_toca_no_bloco_em_que_comeca():
    # 3603,40 é o fim do primeiro bloco e o começo do último: "votou" é do último.
    palavras = _no_corte(
        _fala_do_computador(_FALA[2:4]), (3600.0, 3603.4), (3604.62, 3660.0), (3603.4, 3604.62)
    )

    assert palavras == [("votou", 58.78, 59.16), ("favorável", 59.28, 59.88)]


# ─── fim que não serve e legenda do YouTube ──────────────────────────────────


@pytest.mark.parametrize("fim", [3603.0, 3602.0, None])
def test_fim_que_nao_vem_depois_do_inicio_nao_vai_para_o_corte(fim):
    """O modelo às vezes dá duração zero, ou não dá o fim. Deixado no tempo da live,
    esse fim pareceria válido no corte; sem ele, vale o começo da palavra seguinte."""
    fala = _fala_do_computador([(" a", 3603.0, fim), (" gente", 3603.12, 3603.4)])

    palavras = _no_corte(fala, (3600.0, 3660.0))

    assert palavras == [("a", 3.0, None), ("gente", 3.12, 3.4)]


def test_a_legenda_do_youtube_continua_sem_o_fim():
    transcricao = [
        {
            "start": 3603.0,
            "end": 3606.0,
            "texto": "a gente votou",
            "palavras": [
                {"texto": "a", "inicio_seg": 3603.0},
                {"texto": "gente", "inicio_seg": 3603.4},
                {"texto": "votou", "inicio_seg": 3605.0},
            ],
        }
    ]
    mantidos = [{"start": 3600.0, "end": 3604.0}, {"start": 3604.5, "end": 3660.0}]

    final = TimelineMath.recalcular_transcricao(transcricao, mantidos)

    assert final[0]["palavras"] == [
        {"texto": "a", "inicio_seg": 3.0},
        {"texto": "gente", "inicio_seg": 3.4},
        {"texto": "votou", "inicio_seg": 4.5},
    ]


# ─── do banco à legenda do short ─────────────────────────────────────────────


@pytest_asyncio.fixture
async def banco(monkeypatch):
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    fabrica = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(corte_module, "AsyncSessionLocal", fabrica)
    monkeypatch.setattr(transcricao_fiel, "AsyncSessionLocal", fabrica)
    yield fabrica
    await engine.dispose()


@pytest.mark.asyncio
async def test_ressincronizar_conserta_a_legenda_do_short(banco):
    """O corte sincronizado antes da D-1291 guarda o fim errado; o "Atualizar
    transcrição" do Editor refaz a transcrição do corte e a legenda fica certa."""
    raw = _fala_do_computador()
    gravada_antes = [{**raw[0], "palavras": [{**p} for p in raw[0]["palavras"]]}]
    for palavra in gravada_antes[0]["palavras"]:
        palavra["inicio_seg"] = round(palavra["inicio_seg"] - _INICIO_DO_CORTE, 3)
    async with banco() as db:
        db.add(Projeto(id="p1", youtube_url="u", transcricao_raw=json.dumps(raw)))
        db.add(
            Corte(
                id="c1",
                projeto_id="p1",
                numero=1,
                inicio_hms="01:00:00",
                fim_hms="01:01:00",
                inicio_seg=_INICIO_DO_CORTE,
                fim_seg=_INICIO_DO_CORTE + 60,
                desvios=json.dumps([{"inicio_seg": 3603.4, "fim_seg": 3604.62}]),
                transcricao_final=json.dumps(gravada_antes),
            )
        )
        await db.commit()

    await CorteService.sincronizar_transcricao_corte("c1")
    legenda = await legendas_short.montar_do_short("c1", inicio_seg=2.0, fim_seg=30.0)

    assert [(c["text"], c["startMs"], c["endMs"]) for c in legenda.captions] == [
        ("a", 1000, 1120),
        (" gente", 1120, 1400),
        (" e", 1400, 1480),
        (" explicou", 1480, 1980),
    ]
