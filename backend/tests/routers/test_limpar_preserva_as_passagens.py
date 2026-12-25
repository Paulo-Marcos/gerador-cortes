"""RN-15: o Limpar guarda o vídeo do que foi guardado para um tema, e só então apaga a live.

Com ffmpeg de verdade: a promessa é sobre arquivo no disco, e um dublê só provaria a si mesmo.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import threading
from pathlib import Path

import pytest
import pytest_asyncio
from app import database
from app.infrastructure import video_da_passagem
from app.migrations import migrar_schema
from app.models import Corte, PassagemGuardada, Projeto, Tema
from app.routers import projetos as rota_projetos
from app.routers import temas as rota_temas
from app.routers.errors import registrar_tratadores
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="precisa do ffmpeg"),
]

_VIDEO = "abcdefghijk"
_DURACAO = 60


def _rodar(*cmd: str) -> str:
    return subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=60).stdout


def _bordas(arquivo: Path, trilha: str) -> tuple[float, float]:
    saida = _rodar(
        *("ffprobe", "-v", "error", "-select_streams", trilha),
        *("-show_entries", "packet=pts_time", "-of", "csv=p=0", str(arquivo)),
    )
    instantes = [float(linha.split(",")[0]) for linha in saida.split()]
    return min(instantes), max(instantes)


def _cor_no_instante(arquivo: Path, instante: float) -> bytes:
    """O quadro que está em `instante` no relógio do próprio arquivo, encolhido a 1 pixel."""
    return subprocess.run(
        [
            *("ffmpeg", "-v", "error", "-nostdin", "-copyts", "-i", str(arquivo)),
            *("-vf", f"select=gte(t\\,{instante}),scale=1:1", "-frames:v", "1"),
            *("-f", "rawvideo", "-pix_fmt", "gray", "-"),
        ],
        check=True,
        capture_output=True,
        timeout=60,
    ).stdout


@pytest.fixture(scope="module")
def live_pronta(tmp_path_factory) -> bytes:
    """Um minuto que clareia aos poucos: o brilho diz o instante. Quadro-chave a cada 5 s."""
    destino = tmp_path_factory.mktemp("live") / "video.mkv"
    _rodar(
        *("ffmpeg", "-v", "error", "-nostdin", "-y"),
        *(
            "-f",
            "lavfi",
            "-i",
            f"color=black:s=64x64:r=10:d={_DURACAO},geq=lum='16+T*3':cb=128:cr=128",
        ),
        *("-f", "lavfi", "-i", f"sine=d={_DURACAO}"),
        *("-c:v", "libx264", "-preset", "ultrafast", "-g", "50", "-c:a", "aac", str(destino)),
    )
    return destino.read_bytes()


@pytest.fixture
def raiz(monkeypatch, tmp_path, live_pronta) -> Path:
    from app.core import channel_paths

    original = channel_paths.projetos_dir
    for modulo in list(sys.modules.values()):
        if getattr(modulo, "projetos_dir", None) is original:
            monkeypatch.setattr(modulo, "projetos_dir", lambda: tmp_path)
    corte = tmp_path / "p1" / "cortes" / "c1"
    corte.mkdir(parents=True)
    (tmp_path / "p1" / "video.mkv").write_bytes(live_pronta)
    (corte / "clip_raw.mkv").write_bytes(b"bruto")
    return tmp_path


@pytest_asyncio.fixture
async def sessoes(monkeypatch, tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'canal.db'}")
    async with engine.begin() as conn:
        await migrar_schema(conn)
    fabrica = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    antiga = database.AsyncSessionLocal
    for modulo in list(sys.modules.values()):
        if getattr(modulo, "AsyncSessionLocal", None) is antiga:
            monkeypatch.setattr(modulo, "AsyncSessionLocal", fabrica)
    async with fabrica() as db, db.begin():
        db.add(
            Projeto(
                id="p1",
                youtube_url=f"https://youtu.be/{_VIDEO}",
                duracao_segundos=_DURACAO,
                arquivo_video_path="video.mkv",
            )
        )
        db.add(Corte(id="c1", projeto_id="p1", numero=1, inicio_seg=0, fim_seg=_DURACAO))
        db.add_all([Tema(id="t1", nome="Platão", chave="platao")])
        db.add_all([Tema(id="t2", nome="Ética", chave="etica")])
    yield fabrica
    await engine.dispose()


@pytest_asyncio.fixture
async def api(sessoes, raiz):
    app = FastAPI()
    registrar_tratadores(app)
    app.include_router(rota_temas.router, prefix="/api/temas")
    app.include_router(rota_projetos.router, prefix="/api/projetos")

    async def do_teste():
        async with sessoes() as db:
            yield db

    app.dependency_overrides[database.get_db] = do_teste
    async with AsyncClient(transport=ASGITransport(app), base_url="http://teste") as cliente:
        yield cliente


def _passagem(id_: str, inicio: float, fim: float, tema: str = "t1", video: str = _VIDEO):
    return PassagemGuardada(
        id=id_, tema_id=tema, video_id=video, url_da_live="u", inicio_seg=inicio, fim_seg=fim
    )


async def _semear(sessoes, *passagens: PassagemGuardada) -> None:
    async with sessoes() as db, db.begin():
        db.add_all(passagens)


async def _limpar(api):
    return await api.post("/api/projetos/p1/limpar-arquivos")


async def _limpa(sessoes) -> bool:
    async with sessoes() as db:
        return bool((await db.get(Projeto, "p1")).arquivos_limpos)


def _copias(raiz: Path) -> list[Path]:
    return sorted((raiz / "_passagens").glob("*"))


def _nada_saiu(raiz: Path, live: bytes) -> bool:
    return (raiz / "p1" / "video.mkv").read_bytes() == live and (
        raiz / "p1" / "cortes" / "c1" / "clip_raw.mkv"
    ).exists()


@pytest.mark.asyncio
async def test_a_live_sai_e_cada_passagem_fica_inteira_no_tempo_da_live(
    api, sessoes, raiz, live_pronta, tmp_path_factory
):
    await _semear(sessoes, _passagem("a", 0.0, 4.0), _passagem("b", 23.4, 31.7))

    corpo = (await _limpar(api)).json()

    assert not (raiz / "p1" / "video.mkv").exists()
    assert await _limpa(sessoes)
    for inicio, fim in ((0.0, 4.0), (23.4, 31.7)):
        copia = video_da_passagem.caminho(_VIDEO, inicio, fim)
        for trilha in ("v:0", "a:0"):
            primeiro, ultimo = _bordas(copia, trilha)
            assert primeiro <= inicio + 0.05
            assert ultimo >= fim
    # O mesmo instante mostra o mesmo quadro na live e na cópia: o relógio é o da live.
    live = tmp_path_factory.mktemp("antes") / "live.mkv"
    live.write_bytes(live_pronta)
    copia = video_da_passagem.caminho(_VIDEO, 23.4, 31.7)
    assert _cor_no_instante(copia, 28.0) == _cor_no_instante(live, 28.0)
    assert _cor_no_instante(copia, 28.0) != _cor_no_instante(live, 24.0)

    ocupado = sum(c.stat().st_size for c in _copias(raiz))
    assert ocupado < len(live_pronta)
    assert (corpo["passagens_com_video"], corpo["passagens_sem_video"]) == (2, 0)
    assert corpo["passagens_mb"] == round(ocupado / 1_000_000, 1)


@pytest.mark.asyncio
async def test_a_passagem_que_vai_ate_o_fim_da_live_tambem_fica(api, sessoes, raiz):
    await _semear(sessoes, _passagem("a", 50.0, _DURACAO + 0.4))
    assert (await _limpar(api)).status_code == 200
    (copia,) = _copias(raiz)
    assert _bordas(copia, "v:0")[1] > _DURACAO - 1


@pytest.mark.asyncio
async def test_sem_passagem_a_live_e_limpa_como_antes(api, sessoes, raiz):
    # A de outra live não conta: ela não sai deste vídeo.
    await _semear(sessoes, _passagem("z", 5.0, 9.0, video="outra-live0"))

    corpo = (await _limpar(api)).json()

    assert not (raiz / "p1" / "video.mkv").exists()
    assert not (raiz / "p1" / "cortes" / "c1" / "clip_raw.mkv").exists()
    assert await _limpa(sessoes)
    assert not (raiz / "_passagens").exists()
    assert (corpo["passagens_com_video"], corpo["passagens_mb"]) == (0, 0)


@pytest.mark.asyncio
@pytest.mark.parametrize("defeito", ["ffmpeg cai no meio", "cópia sai curta", "sem som"])
async def test_copia_que_falha_no_meio_nao_deixa_apagar_nada(
    api, sessoes, raiz, live_pronta, monkeypatch, defeito
):
    """A primeira passagem copia bem; a segunda falha. Nada da live pode ter saído."""
    await _semear(sessoes, _passagem("a", 5.0, 9.0), _passagem("b", 30.0, 45.0))
    de_verdade = video_da_passagem._comando

    def comando(original, saida, inicio, fim):
        if inicio == 5.0:
            return de_verdade(original, saida, inicio, fim)
        if defeito == "cópia sai curta":
            return de_verdade(original, saida, inicio, fim - 5)
        if defeito == "sem som":
            return [p for p in de_verdade(original, saida, inicio, fim) if p != "0:a:0"][:-5] + [
                *("0:v:0", "-c", "copy", "-f", "matroska", str(saida))
            ]
        return [
            sys.executable,
            "-c",
            f"open({str(saida)!r}, 'wb').write(b'x'); raise SystemExit(1)",
        ]

    monkeypatch.setattr(video_da_passagem, "_comando", comando)

    resposta = await _limpar(api)

    assert resposta.status_code == 400
    assert resposta.json()["detail"].startswith("Nada foi apagado")
    assert "0:30 → 0:45" in resposta.json()["detail"].replace("00:00:", "0:").replace("00:", "0:")
    falta_disco = "espaço em disco" in resposta.json()["detail"]
    assert falta_disco == (defeito == "ffmpeg cai no meio")
    assert _nada_saiu(raiz, live_pronta)
    assert not await _limpa(sessoes)
    # Nem resto da cópia que falhou; a que ficou boa espera a próxima tentativa.
    assert _copias(raiz) == [video_da_passagem.caminho(_VIDEO, 5.0, 9.0)]

    monkeypatch.setattr(video_da_passagem, "_comando", de_verdade)
    assert (await _limpar(api)).json()["passagens_com_video"] == 2
    assert not (raiz / "p1" / "video.mkv").exists()


@pytest.mark.asyncio
async def test_video_no_disco_mais_curto_que_a_passagem_nao_e_apagado(
    api, sessoes, raiz, live_pronta
):
    """Um download pela metade: apagar levaria o que ainda dá para recuperar dele."""
    await _semear(sessoes, _passagem("a", 50.0, 80.0))
    assert (await _limpar(api)).status_code == 400
    assert _nada_saiu(raiz, live_pronta)


@pytest.mark.asyncio
async def test_passagem_guardada_durante_a_copia_tambem_fica(api, sessoes, raiz, monkeypatch):
    await _semear(sessoes, _passagem("a", 5.0, 9.0))
    de_verdade = video_da_passagem.copiar
    chegou = False

    async def copiar(*args):
        nonlocal chegou
        await de_verdade(*args)
        if not chegou:
            chegou = True
            await _semear(sessoes, _passagem("b", 30.0, 35.0))

    monkeypatch.setattr(video_da_passagem, "copiar", copiar)

    assert (await _limpar(api)).json()["passagens_com_video"] == 2
    assert video_da_passagem.caminho(_VIDEO, 30.0, 35.0).exists()


@pytest.mark.asyncio
async def test_passagem_tirada_do_tema_durante_a_copia_nao_deixa_video_orfao(
    api, sessoes, raiz, monkeypatch
):
    await _semear(sessoes, _passagem("a", 5.0, 9.0), _passagem("b", 30.0, 35.0))
    de_verdade = video_da_passagem.copiar

    async def copiar(original, destino, inicio, fim):
        if inicio == 5.0:
            assert (await api.delete("/api/temas/passagens/b")).status_code == 204
        await de_verdade(original, destino, inicio, fim)

    monkeypatch.setattr(video_da_passagem, "copiar", copiar)

    assert (await _limpar(api)).json()["passagens_com_video"] == 1
    assert _copias(raiz) == [video_da_passagem.caminho(_VIDEO, 5.0, 9.0)]


@pytest.mark.asyncio
async def test_a_copia_vai_para_o_disco_fora_do_event_loop(api, sessoes, raiz, monkeypatch):
    await _semear(sessoes, _passagem("a", 5.0, 9.0))
    threads = []
    monkeypatch.setattr(
        video_da_passagem.os, "fsync", lambda _fd: threads.append(threading.current_thread())
    )
    assert (await _limpar(api)).status_code == 200
    assert threads and threading.main_thread() not in threads


@pytest.mark.asyncio
async def test_limpar_de_novo_mantem_a_copia_boa_e_refaz_a_estragada(
    api, sessoes, raiz, live_pronta
):
    await _semear(sessoes, _passagem("a", 5.0, 9.0), _passagem("b", 30.0, 35.0))
    await _limpar(api)
    boa, estragada = (video_da_passagem.caminho(_VIDEO, *i) for i in ((5.0, 9.0), (30.0, 35.0)))
    antes = boa.stat().st_mtime_ns
    inteira = estragada.stat().st_size
    estragada.write_bytes(estragada.read_bytes()[:200])
    (raiz / "p1" / "video.mkv").write_bytes(live_pronta)

    assert (await _limpar(api)).status_code == 200

    assert boa.stat().st_mtime_ns == antes
    assert estragada.stat().st_size == inteira


@pytest.mark.asyncio
async def test_sem_o_video_da_live_diz_que_a_passagem_ficou_so_com_a_fala(api, sessoes, raiz):
    await _semear(sessoes, _passagem("a", 5.0, 9.0))
    (raiz / "p1" / "video.mkv").unlink()

    corpo = (await _limpar(api)).json()

    assert (corpo["passagens_com_video"], corpo["passagens_sem_video"]) == (0, 1)
    assert await _limpa(sessoes)


@pytest.mark.asyncio
async def test_a_copia_sobrevive_a_exclusao_da_live(api, sessoes, raiz):
    await _semear(sessoes, _passagem("a", 5.0, 9.0))
    await _limpar(api)
    assert (await api.delete("/api/projetos/p1")).status_code == 200
    assert not (raiz / "p1").exists()
    assert len(_copias(raiz)) == 1


@pytest.mark.asyncio
async def test_dois_temas_dividem_o_arquivo_que_so_sai_com_o_ultimo(api, sessoes, raiz):
    await _semear(sessoes, _passagem("a", 5.0, 9.0), _passagem("b", 5.0, 9.0, tema="t2"))
    await _limpar(api)
    (copia,) = _copias(raiz)
    pagina = (await api.get("/api/temas/passagens")).json()
    assert pagina["espaco_dos_videos_mb"] == round(copia.stat().st_size / 1_000_000, 1)

    await api.delete("/api/temas/passagens/a")
    assert copia.exists()
    await api.delete("/api/temas/passagens/b")
    assert not copia.exists()
    assert (await api.get("/api/temas/passagens")).json()["espaco_dos_videos_mb"] == 0
