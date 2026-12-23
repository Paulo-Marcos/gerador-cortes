"""RN-58: a fila que confere, o que fica guardado e as rotas que a tela chama."""

import asyncio
import os

import pytest
import pytest_asyncio
from app.config import settings
from app.infrastructure import legenda_do_render
from app.main import app
from app.models import Base, Corte, Projeto, Short, StatusShort
from app.services import conferencia_da_legenda as servico
from app.services.render import render_short
from app.services.shorts_progress import LugarDoShort, ShortsProgress
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

_PALAVRAS = [f"palavra{i}" for i in range(30)]
_CAPTIONS = [
    {"text": f" {p}", "startMs": i * 500, "endMs": i * 500 + 300} for i, p in enumerate(_PALAVRAS)
]


def _voz(atraso=0.0) -> list[dict]:
    return [
        {"texto": p, "inicio_seg": i * 0.5 + atraso, "fim_seg": i * 0.5 + atraso + 0.3}
        for i, p in enumerate(_PALAVRAS)
    ]


@pytest.fixture(autouse=True)
def rodada_limpa():
    servico._rodada = servico._Rodada()
    yield
    servico._rodada = servico._Rodada()


@pytest_asyncio.fixture
async def shorts(monkeypatch, tmp_path):
    """Dois shorts renderizados, com vídeo e legenda na pasta; devolve os vídeos."""
    from app.core import channel_paths

    monkeypatch.setattr(channel_paths, "projetos_dir", lambda: tmp_path)
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(servico, "AsyncSessionLocal", factory)

    videos = {}
    async with factory() as db:
        db.add(Projeto(id="p1", youtube_url="u"))
        db.add(
            Corte(
                id="c1",
                projeto_id="p1",
                numero=1,
                inicio_seg=0,
                fim_seg=60,
                inicio_hms="0",
                fim_hms="1",
            )
        )
        for numero, short_id in enumerate(("s1", "s2"), start=1):
            video = tmp_path / "p1" / "cortes" / "c1" / "shorts" / short_id / "short.mp4"
            video.parent.mkdir(parents=True)
            video.write_bytes(b"video")
            legenda_do_render.gravar(video, _CAPTIONS, "asr_local")
            videos[short_id] = video
            db.add(
                Short(
                    id=short_id,
                    corte_id="c1",
                    numero=numero,
                    status=StatusShort.RENDERIZADO,
                    arquivo_short_path=f"cortes/c1/shorts/{short_id}/short.mp4",
                )
            )
        await db.commit()
    yield videos
    await engine.dispose()


@pytest.fixture
def ouvir(monkeypatch):
    """A transcrição de mentira: o que ela "ouve" em cada vídeo, e quais ouviu."""
    monkeypatch.setattr(settings, "asr_local_habilitado", True)
    monkeypatch.setattr(servico.asr_local, "instalado", lambda: True)

    class _Ouvido:
        voz: list[dict] | None = _voz()
        ouvidos: list[str] = []
        ao_ouvir = staticmethod(lambda _video: None)

    ouvido = _Ouvido()
    ouvido.ouvidos = []

    async def transcrever(video):
        ouvido.ouvidos.append(video.parent.name)
        ouvido.ao_ouvir(video)
        await asyncio.sleep(0)
        return ouvido.voz

    monkeypatch.setattr(servico.asr_local, "transcrever_palavras", transcrever)
    return ouvido


async def _conferir(*short_ids) -> dict[str, dict]:
    servico.pedir(list(short_ids))
    await servico._rodada.tarefa
    return await _por_short()


async def _por_short() -> dict[str, dict]:
    return {s["short_id"]: s for s in (await servico.listar())["shorts"]}


@pytest.mark.asyncio
async def test_short_sincronizado_e_quem_nao_foi_conferido(shorts, ouvir):
    por_short = await _conferir("s1")

    assert por_short["s1"]["situacao"] == "sincronizada"
    assert por_short["s1"]["palavras_casadas"] == 30
    assert por_short["s2"]["situacao"] == "nao_conferida"


@pytest.mark.asyncio
async def test_fora_guarda_quanto_como_e_onde(shorts, ouvir):
    ouvir.voz = _voz(atraso=0.4)

    fora = (await _conferir("s1"))["s1"]

    assert fora["situacao"] == "fora"
    assert (fora["desvio_ms"], fora["padrao"], fora["comeca_em_seg"]) == (400, "constante", 0.0)
    assert fora["renderizar_resolve"] is False


@pytest.mark.asyncio
@pytest.mark.parametrize("fonte", ["auto_legenda", ""])
async def test_renderizar_de_novo_resolve_a_legenda_do_youtube_e_a_antiga(shorts, ouvir, fonte):
    ouvir.voz = _voz(atraso=0.4)
    legenda_do_render.gravar(shorts["s1"], _CAPTIONS, fonte)

    assert (await _conferir("s1"))["s1"]["renderizar_resolve"] is True


@pytest.mark.asyncio
async def test_transcricao_desligada_ou_ausente_nao_vira_sincronizada(shorts, ouvir, monkeypatch):
    monkeypatch.setattr(servico.asr_local, "instalado", lambda: False)
    assert (await _conferir("s1"))["s1"]["motivo"] == "transcricao_nao_instalada"

    monkeypatch.setattr(settings, "asr_local_habilitado", False)
    sem_medida = (await _conferir("s1"))["s1"]

    assert (sem_medida["situacao"], sem_medida["motivo"]) == ("sem_medida", "transcricao_desligada")
    assert ouvir.ouvidos == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("voz", "motivo"), [(None, "transcricao_falhou"), ([], "sem_fala"), (_voz()[:5], None)]
)
async def test_transcricao_que_nao_ajuda_diz_por_que(shorts, ouvir, voz, motivo):
    ouvir.voz = voz

    sem_medida = (await _conferir("s1"))["s1"]

    assert sem_medida["situacao"] == "sem_medida"
    assert sem_medida["motivo"] == (motivo or "poucas_palavras")


@pytest.mark.asyncio
async def test_sem_legenda_sem_referencia_e_sem_arquivo(shorts, ouvir):
    legenda_do_render.gravar(shorts["s1"], [], "asr_local")
    (shorts["s2"].with_name("short.mp4.legenda.json")).unlink()

    por_short = await _conferir("s1", "s2")

    assert por_short["s1"]["motivo"] == "sem_legenda"
    assert por_short["s2"]["motivo"] == "sem_referencia"
    shorts["s1"].unlink()
    assert (await _conferir("s1"))["s1"]["motivo"] == "sem_arquivo"


@pytest.mark.asyncio
async def test_renderizado_de_novo_fica_desatualizado_sem_os_numeros_velhos(shorts, ouvir):
    ouvir.voz = _voz(atraso=0.4)
    await _conferir("s1")

    shorts["s1"].write_bytes(b"video novo")

    velho = (await _por_short())["s1"]
    assert (velho["situacao"], velho["desvio_ms"]) == ("desatualizada", 0)


@pytest.mark.asyncio
async def test_renderizado_no_meio_da_medida_nao_herda_o_resultado(shorts, ouvir):
    ouvir.ao_ouvir = lambda video: video.write_bytes(b"video trocado no meio")

    assert (await _conferir("s1"))["s1"]["situacao"] == "desatualizada"


@pytest.mark.asyncio
async def test_conferir_de_novo_troca_o_resultado(shorts, ouvir):
    ouvir.voz = _voz(atraso=0.4)
    await _conferir("s1")
    ouvir.voz = _voz()

    de_novo = (await _conferir("s1"))["s1"]

    assert (de_novo["situacao"], de_novo["padrao"]) == ("sincronizada", "")


@pytest.mark.asyncio
async def test_conferir_nao_mexe_no_short(shorts, ouvir):
    """A tela dos prontos ordena pelo `atualizado_em` do short."""

    async def atualizado_em():
        async with servico.AsyncSessionLocal() as db:
            return (await db.get(Short, "s1")).atualizado_em

    antes = await atualizado_em()
    await _conferir("s1")

    assert await atualizado_em() == antes


@pytest.mark.asyncio
async def test_a_fila_anda_um_por_vez_e_nao_repete(shorts, ouvir):
    assert servico.pedir(["s1", "s2", "s1"]) == 2
    assert servico.pedir(["s2"]) == 0
    assert (await _por_short())["s2"]["situacao"] == "na_fila"

    andamento = await servico.listar()
    assert andamento["conferindo"] is True
    assert andamento["total"] == 2

    await servico._rodada.tarefa
    assert ouvir.ouvidos == ["s1", "s2"]
    fim = await servico.listar()
    assert (fim["conferindo"], fim["feitos"], fim["total"]) == (False, 2, 2)


@pytest.mark.asyncio
async def test_um_short_com_defeito_nao_para_a_fila(shorts, ouvir):
    def quebrar(video):
        if video == shorts["s1"]:
            raise RuntimeError("defeito")

    ouvir.ao_ouvir = quebrar

    por_short = await _conferir("s1", "sumiu", "s2")

    assert por_short["s1"]["situacao"] == "nao_conferida"
    assert por_short["s2"]["situacao"] == "sincronizada"


@pytest.mark.asyncio
async def test_parar_esvazia_a_fila_e_aceita_pedido_novo_na_hora(shorts, ouvir, monkeypatch):
    preso = asyncio.Event()

    async def nunca_termina(_video):
        preso.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(servico.asr_local, "transcrever_palavras", nunca_termina)
    servico.pedir(["s1", "s2"])
    antiga = servico._rodada.tarefa
    await asyncio.wait_for(preso.wait(), timeout=5)
    assert (await _por_short())["s1"]["situacao"] == "conferindo"

    async def ouve(_video):
        return _voz()

    monkeypatch.setattr(servico.asr_local, "transcrever_palavras", ouve)
    # Sem respiro entre os dois: a tarefa cancelada ainda não saiu quando o pedido chega.
    servico.parar()
    por_short = await _conferir("s2")

    assert (await servico.listar())["conferindo"] is False
    assert por_short["s1"]["situacao"] == "nao_conferida"
    assert por_short["s2"]["situacao"] == "sincronizada"
    assert antiga.cancelled()


def test_parar_sem_nada_rodando_nao_e_erro():
    servico.parar()


# ─── Depois do render ────────────────────────────────────────────────────────


async def _render(monkeypatch, *, final: bool, falha: BaseException | None = None) -> list:
    pedidos: list[list[str]] = []

    async def lugar(_short_id):
        return LugarDoShort("p1", "c1", "s1", 1)

    async def renderizar(_short_id):
        if falha:
            raise falha

    monkeypatch.setattr(render_short, "localizar_short", lugar)
    monkeypatch.setattr(render_short, "renderizar_short", renderizar)
    monkeypatch.setattr(render_short, "renderizar_previa", renderizar)
    monkeypatch.setattr(servico, "pedir", pedidos.append)
    ShortsProgress.iniciar("s1", estagio="final" if final else "previa")
    await render_short._renderizar_em_background("s1", final=final)
    return pedidos


@pytest.mark.asyncio
async def test_o_render_final_pede_a_conferencia(monkeypatch):
    assert await _render(monkeypatch, final=True) == [["s1"]]


@pytest.mark.asyncio
async def test_previa_e_render_que_falhou_nao_pedem(monkeypatch):
    assert await _render(monkeypatch, final=False) == []
    assert await _render(monkeypatch, final=True, falha=RuntimeError("x")) == []


@pytest.mark.asyncio
async def test_render_cancelado_nao_pede(monkeypatch):
    pedidos: list = []
    monkeypatch.setattr(servico, "pedir", pedidos.append)
    with pytest.raises(asyncio.CancelledError):
        await _render(monkeypatch, final=True, falha=asyncio.CancelledError())
    assert pedidos == []


# ─── As rotas ────────────────────────────────────────────────────────────────


def test_as_rotas_chamam_o_servico(monkeypatch):
    chamadas: list = []
    monkeypatch.setattr(servico, "pedir", lambda ids: chamadas.append(ids) or len(ids))
    monkeypatch.setattr(servico, "parar", lambda: chamadas.append("parar"))

    async def listar():
        return {"shorts": [], "conferindo": False, "feitos": 0, "total": 0}

    monkeypatch.setattr(servico, "listar", listar)
    cliente = TestClient(app)
    rota = "/api/shorts/conferencia-da-legenda"

    assert cliente.get(rota).json()["shorts"] == []
    assert cliente.post(rota, json={"short_ids": ["s1", "s2"]}).json() == {"na_fila": 2}
    assert cliente.post(f"{rota}/parar").json() == {"parada": True}
    assert chamadas == [["s1", "s2"], "parar"]


def test_mtime_igual_com_tamanho_diferente_ja_e_outro_arquivo(tmp_path):
    video = tmp_path / "short.mp4"
    video.write_bytes(b"a")
    antes = legenda_do_render.assinatura(video)
    quando = video.stat().st_mtime_ns
    video.write_bytes(b"ab")
    os.utime(video, ns=(quando, quando))

    assert legenda_do_render.assinatura(video) != antes
