"""O lote de sentimento do ranking não insiste, não apaga nota e não roda em dobro (D-1270).

Medido em 02/12/2026: depois de "You've hit your 5-hour limit", o lote seguiu chamando
o Claude live por live, gravou 5,0 por cima das notas que existiam e ficou valendo 24 h.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
import pytest_asyncio
from app.domain.live_candidata.ranking_lives import PesosRanking
from app.infrastructure import claude_cli_client
from app.infrastructure.json_da_ia import RespostaSemJson
from app.infrastructure.youtube_data_api import ComentarioTopo, VideoResumo, VideoStats
from app.models import Base, LiveCandidata, StatusLiveCandidata
from app.services import ranking_lives, sentimento_do_ranking
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

LIMITE = claude_cli_client.LimiteDoClaude("You've hit your 5-hour limit · resets 3:10pm")
NOTA = {"score": 8.0, "destaques": ["público adorou"]}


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
    monkeypatch.setattr(ranking_lives, "AsyncSessionLocal", fabrica)
    yield fabrica
    await engine.dispose()


class MundoExterno:
    """YouTube e Claude de mentira: o que cada um responde e quantas vezes foi chamado."""

    def __init__(self) -> None:
        self.lives = ["v1", "v2", "v3"]
        self.responder: Callable[[str], dict] = lambda _vid: dict(NOTA)
        self.sem_comentarios: set[str] = set()
        self.likes = 100
        self.comentarios_da_live = 10
        self.sem_stats: set[str] = set()
        self.chamadas_ao_claude: list[str] = []
        self.buscas_no_youtube = 0

    async def buscar_videos(self, *_args, **_kwargs) -> list[VideoResumo]:
        self.buscas_no_youtube += 1
        return [
            VideoResumo(
                video_id=vid,
                canal_id="UC1",
                canal_titulo="Canal",
                titulo=f"Live {vid}",
                thumbnail_url="",
                publicado_em=datetime.now(UTC) - timedelta(days=10),
                duracao_iso="PT1H",
            )
            for vid in self.lives
        ]

    async def stats(self, video_ids):
        return {
            vid: VideoStats(vid, 1000, self.likes, self.comentarios_da_live)
            for vid in video_ids
            if vid not in self.sem_stats
        }

    async def comentarios(self, video_id, **_kwargs):
        if video_id in self.sem_comentarios:
            return []
        return [ComentarioTopo(autor="a", texto=video_id, likes=1, publicado_em=datetime.now(UTC))]

    async def claude(self, prompt, **_kwargs):
        video_id = prompt.split()[-1]
        self.chamadas_ao_claude.append(video_id)
        await asyncio.sleep(0)
        resposta = self.responder(video_id)
        if isinstance(resposta, Exception):
            raise resposta
        return resposta


@pytest.fixture
def mundo(monkeypatch, banco):
    mundo = MundoExterno()

    async def _resolver(canal):
        return canal

    monkeypatch.setattr(
        ranking_lives.channels,
        "identidade_do_canal_ativo",
        lambda: SimpleNamespace(youtube_channel_id="UC1"),
    )
    monkeypatch.setattr(ranking_lives, "resolver_canal_id", _resolver)
    monkeypatch.setattr(ranking_lives, "buscar_videos_do_canal", mundo.buscar_videos)
    monkeypatch.setattr(ranking_lives, "buscar_stats_videos", mundo.stats)
    monkeypatch.setattr(ranking_lives, "_pesos_atuais", lambda: PesosRanking())
    monkeypatch.setattr(sentimento_do_ranking, "buscar_top_comentarios", mundo.comentarios)
    monkeypatch.setattr(claude_cli_client, "generate_json", mundo.claude)
    prompts = sentimento_do_ranking.prompts_utilitarios
    monkeypatch.setattr(prompts, "resolver_prompt", lambda _chave: "{comentarios}")
    monkeypatch.setattr(prompts, "modelos_do_prompt", lambda _chave: ["haiku"])
    return mundo


async def _candidata(banco, video_id: str) -> LiveCandidata:
    async with banco() as db:
        res = await db.execute(select(LiveCandidata).where(LiveCandidata.video_id == video_id))
        return res.scalar_one()


async def _avaliada_antes(banco, video_id: str, *, dias: int = 30, score: float = 8.5) -> None:
    """Live que um lote anterior avaliou há `dias`, com bem menos likes do que hoje."""
    quando = datetime.utcnow() - timedelta(days=dias)
    async with banco() as db:
        db.add(
            LiveCandidata(
                id=f"cand-{video_id}",
                video_id=video_id,
                status=StatusLiveCandidata.PENDENTE,
                sentimento_score=score,
                sentimento_destaques=json.dumps(["nota de antes"]),
                sentimento_avaliado_em=quando,
                sentimento_likes=10,
                sentimento_comentarios=1,
                fetched_at=quando,
            )
        )
        await db.commit()


# ─── 1. O lote para no primeiro aviso de limite ───────────────────────────────


@pytest.mark.asyncio
async def test_lote_para_no_primeiro_aviso_de_limite(mundo, banco):
    mundo.lives = [f"v{i}" for i in range(10)]
    mundo.responder = lambda vid: LIMITE if vid == "v2" else dict(NOTA)

    await ranking_lives.gerar_ranking()

    assert mundo.chamadas_ao_claude == ["v0", "v1", "v2"]
    # 3 lives < ranking_top: as janelas seguintes existem e também não chamam.
    assert mundo.buscas_no_youtube == 4
    assert (await _candidata(banco, "v1")).sentimento_score == 8.0
    assert (await _candidata(banco, "v9")).sentimento_score == 5.0


# ─── 2. Falha não apaga a nota; o lote parado não vale 24 h ───────────────────


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "falha",
    [
        LIMITE,
        claude_cli_client.ClaudeCliError("Claude CLI excedeu o timeout de 300s."),
        RespostaSemJson("não consigo avaliar"),
        ValueError("Resposta JSON não é um objeto"),
    ],
)
async def test_chamada_que_falha_mantem_nota_e_destaques_anteriores(mundo, banco, falha):
    await _avaliada_antes(banco, "v1")
    mundo.responder = lambda _vid: falha

    await ranking_lives.gerar_ranking(forcar_refresh=True)

    v1 = await _candidata(banco, "v1")
    assert (v1.sentimento_score, json.loads(v1.sentimento_destaques)) == (8.5, ["nota de antes"])
    assert v1.views == 1000  # os números do YouTube são os de agora
    v2 = await _candidata(banco, "v2")
    assert (v2.sentimento_score, json.loads(v2.sentimento_destaques)) == (5.0, [])
    assert v2.sentimento_avaliado_em is None


@pytest.mark.asyncio
async def test_nota_mantida_entra_na_pontuacao(mundo, banco):
    await _avaliada_antes(banco, "v1", score=9.0)
    await _avaliada_antes(banco, "v2", score=6.0)
    mundo.responder = lambda _vid: LIMITE

    await ranking_lives.gerar_ranking(forcar_refresh=True)

    v1, v2 = await _candidata(banco, "v1"), await _candidata(banco, "v2")
    assert v1.pontuacao_total > v2.pontuacao_total


@pytest.mark.asyncio
async def test_live_que_ficou_sem_comentarios_segue_sem_sinal(mundo, banco):
    await _avaliada_antes(banco, "v1")
    mundo.sem_comentarios = {"v1"}

    await ranking_lives.gerar_ranking(forcar_refresh=True)

    v1 = await _candidata(banco, "v1")
    assert (v1.sentimento_score, v1.sentimento_avaliado_em) == (5.0, None)


async def _envelhecer(banco, horas: float) -> None:
    async with banco() as db:
        for candidata in (await db.execute(select(LiveCandidata))).scalars():
            candidata.fetched_at -= timedelta(hours=horas)
        await db.commit()


@pytest.mark.asyncio
async def test_lote_que_parou_no_limite_vale_uma_hora_e_nao_vinte_e_quatro(mundo, banco):
    mundo.responder = lambda vid: LIMITE if vid == "v2" else dict(NOTA)
    await ranking_lives.gerar_ranking()
    buscas = mundo.buscas_no_youtube

    await _envelhecer(banco, 0.9)
    await ranking_lives.gerar_ranking()
    assert mundo.buscas_no_youtube == buscas

    await _envelhecer(banco, 0.2)
    mundo.responder = lambda _vid: dict(NOTA)
    await ranking_lives.gerar_ranking()
    assert mundo.buscas_no_youtube > buscas
    assert (await _candidata(banco, "v3")).sentimento_score == 8.0


@pytest.mark.asyncio
async def test_lote_completo_segue_valendo_vinte_e_quatro_horas(mundo, banco):
    await ranking_lives.gerar_ranking()
    buscas = mundo.buscas_no_youtube

    await _envelhecer(banco, 23)
    await ranking_lives.gerar_ranking()

    assert mundo.buscas_no_youtube == buscas


# ─── 3. Nota boa não se pede de novo ──────────────────────────────────────────


@pytest.mark.asyncio
async def test_janelas_que_se_sobrepoem_avaliam_cada_live_uma_vez(mundo):
    await ranking_lives.gerar_ranking()

    assert mundo.buscas_no_youtube == 4
    assert mundo.chamadas_ao_claude == ["v1", "v2", "v3"]


@pytest.mark.asyncio
@pytest.mark.parametrize("forcar", [False, True], ids=["automatica", "botao"])
async def test_engajamento_parecido_mantem_a_nota_sem_chamar_o_claude(mundo, banco, forcar):
    await ranking_lives.gerar_ranking()
    mundo.chamadas_ao_claude.clear()
    mundo.responder = lambda _vid: {"score": 2.0, "destaques": ["outra"]}
    mundo.likes, mundo.comentarios_da_live = 119, 11
    await _envelhecer(banco, 25)

    await ranking_lives.gerar_ranking(forcar_refresh=forcar)

    assert mundo.chamadas_ao_claude == []
    v1 = await _candidata(banco, "v1")
    assert (v1.sentimento_score, json.loads(v1.sentimento_destaques)) == (8.0, ["público adorou"])
    assert (v1.likes, v1.comentarios) == (119, 11)  # os números do YouTube são refeitos


@pytest.mark.asyncio
@pytest.mark.parametrize(("likes", "comentarios"), [(120, 10), (100, 12), (80, 10)])
async def test_mudanca_relevante_de_likes_ou_comentarios_reavalia(mundo, banco, likes, comentarios):
    await ranking_lives.gerar_ranking()
    mundo.chamadas_ao_claude.clear()
    mundo.responder = lambda _vid: {"score": 2.0, "destaques": []}
    mundo.likes, mundo.comentarios_da_live = likes, comentarios

    await ranking_lives.gerar_ranking(forcar_refresh=True)

    assert mundo.chamadas_ao_claude == ["v1", "v2", "v3"]
    v1 = await _candidata(banco, "v1")
    assert v1.sentimento_score == 2.0
    assert (v1.sentimento_likes, v1.sentimento_comentarios) == (likes, comentarios)


@pytest.mark.asyncio
async def test_crescimento_lento_conta_desde_a_avaliacao(mundo):
    """Cada busca muda menos de 20%; somadas, passam. A conta parte da avaliação."""
    chamadas = []
    for likes in (100, 110, 119, 125):
        mundo.likes = likes
        mundo.chamadas_ao_claude.clear()
        await ranking_lives.gerar_ranking(forcar_refresh=True)
        chamadas.append(len(mundo.chamadas_ao_claude))

    assert chamadas == [3, 0, 0, 3]


@pytest.mark.asyncio
async def test_live_sem_nota_e_tentada_de_novo_com_o_mesmo_engajamento(mundo, banco):
    mundo.responder = lambda _vid: claude_cli_client.ClaudeCliError("timeout")
    await ranking_lives.gerar_ranking()
    mundo.responder = lambda _vid: dict(NOTA)

    await ranking_lives.gerar_ranking(forcar_refresh=True)

    assert (await _candidata(banco, "v1")).sentimento_score == 8.0


@pytest.mark.asyncio
async def test_reavaliacao_que_falhou_e_tentada_de_novo(mundo, banco):
    await ranking_lives.gerar_ranking()
    mundo.likes = 200
    mundo.responder = lambda _vid: claude_cli_client.ClaudeCliError("timeout")
    await ranking_lives.gerar_ranking(forcar_refresh=True)
    assert (await _candidata(banco, "v1")).sentimento_score == 8.0
    mundo.responder = lambda _vid: {"score": 3.0, "destaques": []}

    await ranking_lives.gerar_ranking(forcar_refresh=True)

    assert (await _candidata(banco, "v1")).sentimento_score == 3.0


@pytest.mark.asyncio
async def test_lote_parado_so_deixa_pendente_quem_precisava_de_nota(mundo, banco):
    await ranking_lives.gerar_ranking()
    mundo.lives = ["v0", "v1", "v2", "v3"]
    mundo.responder = lambda _vid: LIMITE

    await ranking_lives.gerar_ranking(forcar_refresh=True)

    pendentes = {v: (await _candidata(banco, v)).sentimento_pendente for v in mundo.lives}
    assert pendentes == {"v0": True, "v1": False, "v2": False, "v3": False}


@pytest.mark.asyncio
async def test_youtube_sem_os_numeros_da_live_nao_e_mudanca(mundo, banco):
    await ranking_lives.gerar_ranking()
    mundo.chamadas_ao_claude.clear()
    mundo.sem_stats = {"v1"}

    await ranking_lives.gerar_ranking(forcar_refresh=True)

    assert mundo.chamadas_ao_claude == []
    assert (await _candidata(banco, "v1")).sentimento_score == 8.0


# ─── 4. Dois pedidos ao mesmo tempo, um lote só ───────────────────────────────


@pytest.mark.asyncio
async def test_dois_pedidos_ao_mesmo_tempo_rodam_um_lote(mundo):
    primeira, segunda = await asyncio.gather(
        ranking_lives.gerar_ranking(), ranking_lives.gerar_ranking(forcar_refresh=True)
    )

    assert mundo.chamadas_ao_claude == ["v1", "v2", "v3"]
    assert mundo.buscas_no_youtube == 4
    assert primeira == segunda


@pytest.mark.asyncio
async def test_quem_desiste_de_esperar_nao_derruba_o_lote_do_outro(mundo, banco):
    desistente = asyncio.create_task(ranking_lives.gerar_ranking(forcar_refresh=True))
    while not mundo.chamadas_ao_claude:
        await asyncio.sleep(0)
    paciente = asyncio.create_task(ranking_lives.gerar_ranking(forcar_refresh=True))
    await asyncio.sleep(0)
    desistente.cancel()

    resposta = await paciente

    assert len(resposta["lives"]) == 3
    assert mundo.chamadas_ao_claude == ["v1", "v2", "v3"]


@pytest.mark.asyncio
async def test_pedido_depois_do_lote_roda_outro(mundo):
    await ranking_lives.gerar_ranking(forcar_refresh=True)
    buscas = mundo.buscas_no_youtube

    await ranking_lives.gerar_ranking(forcar_refresh=True)

    assert mundo.buscas_no_youtube == buscas * 2
