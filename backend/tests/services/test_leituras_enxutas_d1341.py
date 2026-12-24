"""As leituras repetidas pela tela leem só o que usam, e fora do event loop (D-1341).

Medido num banco sintético de 71 MB: a lista de Fires trazia (e ordenava) a
transcrição inteira da live uma vez por Fire, 267 ms contra 29 ms só com as
colunas do cartão.
"""

import subprocess
import threading
from array import array

import pytest
import pytest_asyncio
from app.models import Base, Corte, CorteSnapshot, MetadadoCorte, Projeto, StatusCorte
from app.routers import cortes_helpers
from app.routers import export as export_router
from app.services import listagem_de_projetos, media_proxy
from app.services import shorts as servico_de_shorts
from sqlalchemy import event
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

PESADAS = ("transcricao_raw", "transcricao_corte", "transcricao_final")


@pytest_asyncio.fixture
async def banco(monkeypatch, tmp_path):
    """Uma live com um Fire entregue, e toda consulta que passar pelo banco."""
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    fabrica = async_sessionmaker(engine, expire_on_commit=False)
    async with fabrica() as db:
        db.add(Projeto(id="p1", youtube_url="u", titulo_live="Live", transcricao_raw="[]"))
        db.add(
            Corte(
                id="c1", projeto_id="p1", numero=1, titulo_proposto="Corte 1",
                is_fire=True, status=StatusCorte.APROVADO, transcricao_corte="[]",
                cenas_remotion='[{"tipo": "x"}]', youtube_video_id="yt1",
            )
        )  # fmt: skip
        db.add(MetadadoCorte(id="m1", corte_id="c1", titulo_youtube="Título"))
        await db.commit()

    for modulo in (servico_de_shorts, listagem_de_projetos):
        monkeypatch.setattr(modulo, "AsyncSessionLocal", fabrica)
    for modulo in (servico_de_shorts, listagem_de_projetos, export_router):
        monkeypatch.setattr(modulo, "projetos_dir", lambda: tmp_path)

    consultas: list[str] = []
    event.listen(
        engine.sync_engine, "before_cursor_execute", lambda *args: consultas.append(args[2])
    )
    yield fabrica, consultas
    await engine.dispose()


def _colunas_pesadas(consultas: list[str]) -> set[str]:
    return {coluna for coluna in PESADAS for sql in consultas if coluna in sql}


@pytest.mark.asyncio
async def test_a_lista_de_fires_nao_le_transcricao(banco):
    _, consultas = banco

    (fire,) = await servico_de_shorts.listar_fires_com_bruto()

    assert (fire["corte_id"], fire["projeto_titulo"], fire["titulo"]) == ("c1", "Live", "Corte 1")
    assert _colunas_pesadas(consultas) == set()
    assert not [sql for sql in consultas if CorteSnapshot.__tablename__ in sql]


@pytest.mark.asyncio
async def test_o_status_da_exportacao_nao_le_transcricao(banco):
    fabrica, consultas = banco

    async with fabrica() as db:
        resposta = await export_router.status_export("p1", db)

    (item,) = resposta["cortes"]
    assert item["cenas_geradas"] is True
    assert (item["titulo_youtube"], item["youtube_video_id"]) == ("Título", "yt1")
    assert _colunas_pesadas(consultas) == set()
    # Uma consulta para os cortes e uma para os metadados, contando as automáticas.
    assert len(consultas) == 2


@pytest.mark.asyncio
async def test_a_listagem_de_projetos_consulta_o_disco_fora_do_event_loop(banco, monkeypatch):
    original = listagem_de_projetos._situacao_da_publicacao
    threads = []

    def espiando(da_live):
        threads.append(threading.current_thread())
        return original(da_live)

    monkeypatch.setattr(listagem_de_projetos, "_situacao_da_publicacao", espiando)

    (projeto,) = await listagem_de_projetos.listar_projetos()

    assert projeto["total_publicados"] == 1
    assert threads and threads[0] is not threading.main_thread()


def test_a_duracao_medida_nao_repete_o_ffprobe(tmp_path, monkeypatch):
    """O corte antigo sem duração gravada rodava um ffprobe a cada resposta."""
    clipe = tmp_path / "clip.mkv"
    clipe.write_bytes(b"v")
    monkeypatch.setattr(cortes_helpers, "resolver_do_projeto", lambda *_: clipe)
    monkeypatch.setattr(cortes_helpers, "projetos_dir", lambda: tmp_path)
    respostas = [(1, ""), (0, "12.5\n"), (0, "20.0\n")]
    chamadas = []

    def ffprobe(cmd, **_):
        codigo, saida = respostas[len(chamadas)]
        chamadas.append(cmd)
        return subprocess.CompletedProcess(cmd, codigo, stdout=saida, stderr="falhou")

    monkeypatch.setattr(subprocess, "run", ffprobe)
    corte = Corte(id="c1", projeto_id="p1", arquivo_clip_path="x", duracao_clip_seg=0.0)

    def duracao():
        return cortes_helpers._corte_to_dict(corte)["duracao_clip_seg"]

    assert duracao() == 0.0  # a falha não fica guardada
    assert [duracao(), duracao()] == [12.5, 12.5]
    assert len(chamadas) == 2
    clipe.write_bytes(b"bruto regerado")  # arquivo novo, medida nova
    assert duracao() == 20.0


def test_o_ffmpeg_da_onda_tem_limite_de_tempo(monkeypatch):
    limites = []

    def ffmpeg(cmd, **opcoes):
        limites.append(opcoes.get("timeout"))
        return subprocess.CompletedProcess(cmd, 0, stdout=b"", stderr=b"")

    monkeypatch.setattr(subprocess, "run", ffmpeg)

    assert media_proxy.MediaProxyService._decode_proxy_to_f32("a.m4a") == array("f")
    assert limites[0] and limites[0] > 0


@pytest.mark.asyncio
async def test_os_picos_da_onda_sao_calculados_fora_do_event_loop(banco, monkeypatch, tmp_path):
    """É um laço em Python sobre todas as amostras: 0,2 s de app parado a cada 5 min."""
    servico = media_proxy.MediaProxyService
    proxy = tmp_path / "proxy.m4a"
    proxy.write_bytes(b"a")
    threads = []

    async def gerar_proxy(*_args, **_kwargs):
        return str(proxy)

    def picos(_samples, alvo):
        threads.append(threading.current_thread())
        return [0.0] * alvo

    monkeypatch.setattr(servico, "gerar_audio_proxy", staticmethod(gerar_proxy))
    monkeypatch.setattr(servico, "_decode_proxy_to_f32", staticmethod(lambda _: array("f", [0.5])))
    monkeypatch.setattr(servico, "_calcular_picos", staticmethod(picos))
    monkeypatch.setattr(servico, "get_waveform_path", lambda *_: str(tmp_path / "onda.json"))

    fabrica, _ = banco
    async with fabrica() as db:
        onda = await servico.gerar_waveform_peaks("c1", db)

    assert onda["points"] == len(onda["peaks"]) > 0
    assert threads and threads[0] is not threading.main_thread()
