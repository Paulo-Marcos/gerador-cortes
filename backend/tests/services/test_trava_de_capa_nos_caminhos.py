"""RN-51 em todos os caminhos que publicam (#566).

Sem capa, o vídeo não vai ao YouTube nem ao TikTok; forçado, vai e fica
registrado. Só as bordas são trocadas: o banco é de memória, os destinos anotam
o que receberam e o robô do TikTok não abre navegador.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest
import pytest_asyncio
from app import database
from app.domain.publicacao.publicacao import ModoPublicacao, Plataforma
from app.domain.publicacao.ritmo_publicacao import EstadoItem
from app.models import (
    Base,
    Corte,
    MetadadoCorte,
    MetadadoShort,
    Projeto,
    PublicacaoSemCapa,
    Short,
)
from app.routers import export as rota_export
from app.routers import shorts as rota_shorts
from app.routers.errors import registrar_tratadores
from app.services import destinos_shorts, janela_do_robo, publicacao_lote, trava_de_capa, youtube
from app.services import publicacao_destinos as destinos
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

TODAS = [
    Plataforma.YOUTUBE_SHORTS,
    Plataforma.TIKTOK,
    Plataforma.TIKTOK_HORIZONTAL,
    Plataforma.INSTAGRAM_REELS,
]


class _DestinoQueAnota(destinos.Destino):
    modo = ModoPublicacao.API

    def __init__(self, plataforma: Plataforma, enviados: list) -> None:
        self.plataforma = plataforma
        self._enviados = enviados

    async def publicar(self, pacote):
        self._enviados.append(self.plataforma.value)
        return {"plataforma": self.plataforma.value, "modo": "api", "url": "https://exemplo/1"}


class Ambiente:
    def __init__(self, fabrica, pasta: Path) -> None:
        self.fabrica = fabrica
        self.pasta = pasta
        self.enviados: list[str] = []
        self.robo: list[dict] = []
        self.raias: list = []

    async def dar_capa(self) -> None:
        (self.pasta / "p1" / "capa.jpg").write_bytes(b"capa")
        async with self.fabrica() as db, db.begin():
            (await db.get(MetadadoCorte, "m1")).thumbnail_tiktok_path = "capa.jpg"
            for short_id in ("s1", "s2"):
                (await db.get(MetadadoShort, f"m-{short_id}")).capa_path = "capa.jpg"

    async def forcados(self) -> list[tuple[str, str, str]]:
        async with self.fabrica() as db:
            linhas = (await db.scalars(select(PublicacaoSemCapa))).all()
        assert all(linha.forcado_em for linha in linhas)
        return sorted((linha.alvo_tipo, linha.alvo_id, linha.destino) for linha in linhas)

    async def rodar_lote(self, alvos, plataformas, **opcoes):
        lote = await publicacao_lote.criar(
            alvos=alvos, plataformas=plataformas, opcoes=publicacao_lote.OpcoesDoLote(**opcoes)
        )
        for raia in self.raias:
            await raia
        return lote


def _semear(db) -> None:
    db.add(Projeto(id="p1", youtube_url="u", transcricao_raw="[]"))
    db.add(
        Corte(
            id="c1",
            projeto_id="p1",
            numero=1,
            inicio_seg=0.0,
            fim_seg=600.0,
            titulo_proposto="O corte",
        )
    )
    db.add(MetadadoCorte(id="m1", corte_id="c1"))
    for numero, short_id in enumerate(("s1", "s2"), start=1):
        db.add(
            Short(
                id=short_id,
                corte_id="c1",
                numero=numero,
                titulo_sugerido=f"Trecho {numero}",
                inicio_seg=10.0,
                fim_seg=50.0,
                arquivo_short_path=f"{short_id}.mp4",
            )
        )
        db.add(MetadadoShort(id=f"m-{short_id}", short_id=short_id))


@pytest_asyncio.fixture
async def ambiente(monkeypatch, tmp_path):
    pronto = tmp_path / "p1" / "cortes" / "c1" / "upload_ready"
    pronto.mkdir(parents=True)
    (pronto / "video.mp4").write_bytes(b"v")
    for short_id in ("s1", "s2"):
        (tmp_path / "p1" / f"{short_id}.mp4").write_bytes(b"v")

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
    from app.core import channel_paths

    monkeypatch.setattr(channel_paths, "projetos_dir", lambda: tmp_path)
    monkeypatch.setattr(destinos, "projetos_dir", lambda: tmp_path)
    async with fabrica() as db, db.begin():
        _semear(db)

    amb = Ambiente(fabrica, tmp_path)
    assert destinos_shorts  # o import registra os destinos de verdade, trocados abaixo
    monkeypatch.setattr(
        destinos, "_REGISTRO", {p: _DestinoQueAnota(p, amb.enviados) for p in TODAS}
    )
    monkeypatch.setattr(
        publicacao_lote, "fire_and_forget", lambda coro, name=None: amb.raias.append(coro)
    )
    monkeypatch.setattr(publicacao_lote, "_lote_atual", None)
    monkeypatch.setattr(janela_do_robo, "mostrar", lambda perfil: True)

    async def _robo(pacote, *, corte_id="", **pedido):
        amb.robo.append(pacote)
        return {"passo": "revisar", "resumo": "", "avisos": []}

    monkeypatch.setattr(rota_shorts, "_assistir_no_tiktok", _robo)
    yield amb
    await engine.dispose()


@pytest.fixture
def cliente(ambiente):
    app = FastAPI()
    app.include_router(rota_shorts.router, prefix="/api/shorts")
    app.include_router(rota_export.router, prefix="/api/export")
    registrar_tratadores(app)
    return TestClient(app, raise_server_exceptions=False)


HORIZONTAL = "/api/shorts/corte/c1/publicar/tiktok-horizontal"
SEM_ABRIR = {"abrir_pasta": False}

# (nome, rota, corpo, como se força, o que fica registrado)
AVULSOS = [
    ("short no YouTube", "/api/shorts/s1/publicar/youtube_shorts", None, "query",
     ("short", "s1", "youtube_shorts")),
    ("short no TikTok", "/api/shorts/s1/publicar/tiktok", None, "query", ("short", "s1", "tiktok")),
    ("short pelo robô", "/api/shorts/s1/publicar/tiktok/assistido", {}, "corpo",
     ("short", "s1", "tiktok")),
    ("corte no TikTok", HORIZONTAL, None, "query", ("corte", "c1", "tiktok_horizontal")),
    ("pacote do corte", f"{HORIZONTAL}/staging", SEM_ABRIR, "corpo",
     ("corte", "c1", "tiktok_horizontal")),
    ("corte pelo robô", f"{HORIZONTAL}/assistido", {}, "corpo",
     ("corte", "c1", "tiktok_horizontal")),
]  # fmt: skip
avulsos = pytest.mark.parametrize(
    ("rota", "corpo", "forca", "registro"), [a[1:] for a in AVULSOS], ids=[a[0] for a in AVULSOS]
)


@pytest.mark.asyncio
@avulsos
async def test_avulso_sem_capa_nao_sai_do_app(ambiente, cliente, rota, corpo, forca, registro):
    resposta = cliente.post(rota, json=corpo)

    assert resposta.status_code == 400
    assert resposta.json()["codigo"] == "sem_capa"
    assert "Publicar sem capa" in resposta.json()["detail"]
    assert ambiente.enviados == []
    assert ambiente.robo == [], "o robô nem chega a abrir a aba"
    assert await ambiente.forcados() == []


@pytest.mark.asyncio
@avulsos
async def test_avulso_com_capa_passa_sem_registro(ambiente, cliente, rota, corpo, forca, registro):
    await ambiente.dar_capa()

    assert cliente.post(rota, json=corpo).status_code == 200
    assert ambiente.enviados == [registro[2]]
    assert await ambiente.forcados() == []


@pytest.mark.asyncio
@avulsos
async def test_avulso_forcado_passa_e_fica_registrado(
    ambiente, cliente, rota, corpo, forca, registro
):
    if forca == "query":
        resposta = cliente.post(rota, params={"sem_capa": True})
    else:
        resposta = cliente.post(rota, json={**corpo, "sem_capa": True})

    assert resposta.status_code == 200
    assert ambiente.enviados == [registro[2]]
    assert await ambiente.forcados() == [registro]


@pytest.mark.asyncio
async def test_instagram_segue_publicando_sem_capa(ambiente, cliente):
    assert cliente.post("/api/shorts/s1/publicar/instagram_reels").status_code == 200
    assert ambiente.enviados == ["instagram_reels"]
    assert await ambiente.forcados() == []


SHORTS = [("short", "s1"), ("short", "s2")]
CORTE = [("corte", "c1")]
lotes = pytest.mark.parametrize(
    ("alvos", "plataforma"),
    [
        (SHORTS, Plataforma.YOUTUBE_SHORTS),
        (SHORTS, Plataforma.TIKTOK),
        (CORTE, Plataforma.TIKTOK_HORIZONTAL),
    ],
)


@pytest.mark.asyncio
@lotes
async def test_lote_pula_quem_nao_tem_capa_e_diz_por_que(ambiente, alvos, plataforma):
    lote = await ambiente.rodar_lote(alvos, [plataforma])

    assert [i.estado for i in lote.itens] == [EstadoItem.PULADO] * len(alvos)
    assert all("Publicar sem capa" in i.detalhe for i in lote.itens)
    assert ambiente.enviados == []


@pytest.mark.asyncio
@lotes
async def test_lote_forcado_leva_todos_e_registra_cada_um(ambiente, alvos, plataforma):
    lote = await ambiente.rodar_lote(alvos, [plataforma], sem_capa=True)

    assert [i.estado for i in lote.itens] == [EstadoItem.PUBLICADO] * len(alvos)
    assert await ambiente.forcados() == [(tipo, alvo, plataforma.value) for tipo, alvo in alvos]


@pytest.mark.asyncio
async def test_lote_segue_para_o_proximo_video(ambiente):
    """Faltar capa é do vídeo, não da conta: não pode parar a raia como um erro do robô."""
    await ambiente.dar_capa()
    async with ambiente.fabrica() as db, db.begin():
        (await db.get(MetadadoShort, "m-s1")).capa_path = ""

    lote = await ambiente.rodar_lote(SHORTS, [Plataforma.YOUTUBE_SHORTS])

    assert [i.estado for i in lote.itens] == [EstadoItem.PULADO, EstadoItem.PUBLICADO]


def _validacao(*faltando: str) -> dict:
    checagens = [
        {"id": nome, "label": nome.title(), "ok": nome not in faltando, "bloqueante": True}
        for nome in ("titulo", "thumbnail")
    ]
    return {
        "ok": not faltando,
        "bloqueado": bool(faltando),
        "checagens": checagens,
        "pendencias": [nome.title() for nome in faltando],
        "avisos": [],
    }


@pytest.fixture
def validacao(monkeypatch):
    """O corte longo: o que falta é do teste, e subir vira uma resposta pronta."""

    def _faltando(*itens: str) -> None:
        async def _validar(_corte_id):
            return _validacao(*itens)

        monkeypatch.setattr(youtube.ValidacaoPublicacaoService, "validar", staticmethod(_validar))

    # Passada a validação, o próximo passo é a credencial: parar ali prova que passou.
    monkeypatch.setattr(
        youtube.YouTubeService,
        "_get_credentials",
        staticmethod(lambda: (None, "passou da validação")),
    )
    monkeypatch.setattr(youtube, "projetos_dir", lambda: destinos.projetos_dir())
    return _faltando


@pytest.mark.asyncio
async def test_youtube_longo_sem_capa_responde_o_motivo_e_nao_erro_interno(
    ambiente, cliente, validacao
):
    validacao("thumbnail")

    resposta = cliente.post("/api/export/corte/c1/youtube", json={})

    assert resposta.status_code == 400
    assert resposta.json()["codigo"] == "sem_capa"
    assert "não foi para o YouTube" in resposta.json()["detail"]


@pytest.mark.asyncio
async def test_youtube_longo_com_capa_passa(ambiente, validacao):
    validacao()

    resultado = await youtube.YouTubeService.upload_video("c1")

    assert "passou da validação" in str(resultado)
    assert await ambiente.forcados() == []


@pytest.mark.asyncio
async def test_youtube_longo_forcado_pela_tela_passa_e_fica_registrado(
    ambiente, cliente, validacao
):
    validacao("thumbnail")

    resposta = cliente.post("/api/export/corte/c1/youtube", json={"sem_capa": True})

    assert "passou da validação" in resposta.text
    assert await ambiente.forcados() == [("corte", "c1", "youtube")]


@pytest.mark.asyncio
async def test_forcar_a_capa_nao_dispensa_o_titulo(ambiente, validacao):
    validacao("titulo", "thumbnail")

    resultado = await youtube.YouTubeService.upload_video("c1", sem_capa=True)

    assert resultado["status"] == "erro"
    assert "Titulo" in resultado["mensagem"]
    assert "Thumbnail" not in resultado["mensagem"]
    assert await ambiente.forcados() == [], "o que não subiu não entra no registro"


@pytest.mark.asyncio
async def test_sem_forcar_o_relatorio_mostra_todas_as_pendencias(ambiente):
    relatorio = _validacao("titulo", "thumbnail")

    conferido = await trava_de_capa.conferir_no_youtube("c1", relatorio, sem_capa=False)

    assert conferido == relatorio


def test_todo_envio_a_um_destino_passa_pela_trava():
    """Um caminho novo que chame `destino.publicar` direto publicaria sem conferir.

    Quem chama tem de ter passado pelo `preparar_envio`. Ficam de fora os que não
    são a entrada de um envio: o robô, que é um `Destino` chamando o de cima
    (`super()`), e o cliente do Graph do Instagram, que não é um `Destino`.
    """
    raiz = Path(destinos.__file__).parents[1]
    fora = {"destinos_assistidos.py", "instagram_api.py"}
    sem_trava = []
    for arquivo in raiz.rglob("*.py"):
        if arquivo.name in fora:
            continue
        for funcao in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8"))):
            if not isinstance(funcao, ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            chamadas = {
                n.func.attr
                for n in ast.walk(funcao)
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
            } | {
                n.func.id
                for n in ast.walk(funcao)
                if isinstance(n, ast.Call)
                and isinstance(n.func, ast.Name)
                and n.func.id == "preparar_envio"
            }
            if "publicar" in chamadas and "preparar_envio" not in chamadas:
                sem_trava.append(f"{arquivo.name}::{funcao.name}")
    assert sem_trava == []
