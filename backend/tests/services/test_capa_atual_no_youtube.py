"""O YouTube recebe a capa atual, mesmo trocada depois do render (RN-51).

O render final deixa uma cópia da capa em `upload_ready/`, e era ela que subia: trocar a capa
depois não mudava nada no canal. E, se a atual não se deixa ler, o envio para antes de o vídeo
subir, com o motivo, em vez de publicar a antiga calado.
"""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import pytest
import pytest_asyncio
from app import database
from app.core import channel_paths
from app.domain.publicacao.publicacao import Plataforma
from app.domain.publicacao.ritmo_publicacao import EstadoItem
from app.domain.publicacao.trava_de_capa import SemCapa
from app.infrastructure import youtube_api
from app.models import (
    Base,
    Corte,
    MetadadoCorte,
    MetadadoShort,
    Projeto,
    PublicacaoSemCapa,
    Short,
)
from app.services import (
    agenda_youtube_em_voo,
    jobs_globais,
    publicacao_destinos,
    publicacao_lote,
    studio_youtube,
    validacao_publicacao,
    youtube,
)
from app.services.destinos_shorts import DestinoYouTubeShorts
from app.services.export import ExportService
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool


def _imagem(cor: str) -> bytes:
    saida = io.BytesIO()
    Image.new("RGB", (32, 18), cor).save(saida, "PNG")
    return saida.getvalue()


ANTIGA, NOVA = _imagem("red"), _imagem("blue")


class _YouTubeFalso:
    """Anota os vídeos que subiram e os bytes da capa de cada um."""

    def __init__(self) -> None:
        self.subidos = 0
        self.capas: list[bytes] = []

    def __getattr__(self, _nome: str):
        return lambda *_a, **_k: self

    def insert(self, **pedido):
        if "media_body" in pedido:
            self.subidos += 1
        return self

    def set(self, *, videoId: str, media_body):  # noqa: N803 — o nome é da API
        self.capas.append(media_body.getbytes(0, media_body.size()))
        return self

    def next_chunk(self, **_k):
        return None, {"id": "vid1"}

    def execute(self, **_k):
        return {"id": "x", "items": []}


class Ambiente:
    def __init__(self, fabrica, projeto: Path, canal: _YouTubeFalso) -> None:
        self.fabrica = fabrica
        self.projeto = projeto
        self.canal = canal

    @property
    def do_pacote(self) -> Path:
        return self.projeto / "cortes" / "c1" / "upload_ready" / "thumbnail.jpg"

    async def capa(self, caminho: str, dados: bytes | None) -> None:
        if dados is not None:
            (self.projeto / caminho).write_bytes(dados)
        async with self.fabrica() as db, db.begin():
            (await db.get(MetadadoCorte, "m1")).thumbnail_path = caminho
            (await db.get(MetadadoShort, "ms1")).capa_path = caminho

    async def forcados(self) -> list[str]:
        async with self.fabrica() as db:
            return [linha.destino for linha in await db.scalars(select(PublicacaoSemCapa))]


@pytest_asyncio.fixture
async def ambiente(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    projeto = tmp_path / "p1"
    pronto = projeto / "cortes" / "c1" / "upload_ready"
    pronto.mkdir(parents=True)
    (pronto / "video.mp4").write_bytes(b"v" * 64)
    (projeto / "s1.mp4").write_bytes(b"v")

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
    monkeypatch.setattr(channel_paths, "projetos_dir", lambda: tmp_path)
    for modulo in (youtube, validacao_publicacao, publicacao_destinos):
        monkeypatch.setattr(modulo, "projetos_dir", lambda: tmp_path)

    async def _duracao(_caminho: Path) -> float:
        return 600.0

    monkeypatch.setattr(validacao_publicacao, "probe_duracao", _duracao)
    async with fabrica() as db, db.begin():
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
        db.add(
            MetadadoCorte(
                id="m1",
                corte_id="c1",
                titulo_youtube="Um título de verdade para o corte",
                descricao_youtube="Uma descrição de verdade para o corte. " * 5,
                tags_youtube=json.dumps(["um", "dois", "três"]),
            )
        )
        db.add(
            Short(
                id="s1",
                corte_id="c1",
                numero=1,
                titulo_sugerido="Trecho",
                inicio_seg=10.0,
                fim_seg=50.0,
                arquivo_short_path="s1.mp4",
            )
        )
        db.add(MetadadoShort(id="ms1", short_id="s1"))

    canal = _YouTubeFalso()
    monkeypatch.setattr(youtube, "build", lambda *_a, **_k: canal)
    monkeypatch.setattr(youtube_api, "_cliente", lambda _creds: canal)
    monkeypatch.setattr(
        youtube.YouTubeService, "_get_credentials", staticmethod(lambda: ("creds", None))
    )
    monkeypatch.setattr(studio_youtube, "agendar", lambda *_a, **_k: None)
    monkeypatch.setattr(
        youtube.YouTubeService, "_obter_ou_criar_playlist", staticmethod(lambda *_a: None)
    )
    yield Ambiente(fabrica, projeto, canal)
    await engine.dispose()


async def _enviar_corte(sem_capa: bool = False) -> dict:
    return await youtube.YouTubeService.upload_video("c1", sem_capa=sem_capa)


@pytest.mark.asyncio
async def test_a_capa_trocada_depois_do_render_e_a_que_vai(ambiente: Ambiente) -> None:
    ambiente.do_pacote.write_bytes(ANTIGA)
    await ambiente.capa("nova.png", NOVA)

    resultado = await _enviar_corte()

    assert resultado["status"] == "ok", resultado
    assert ambiente.canal.capas == [NOVA]


ILEGIVEIS = pytest.mark.parametrize(
    ("dados", "motivo"),
    [(None, "não está mais no disco"), (b"", "vazio"), (b"isto nao e imagem", "imagem")],
    ids=["sumiu", "vazio", "estragado"],
)


@pytest.mark.asyncio
@ILEGIVEIS
async def test_sem_ler_a_atual_recusa_antes_de_subir_e_diz_por_que(
    ambiente: Ambiente, dados: bytes | None, motivo: str
) -> None:
    ambiente.do_pacote.write_bytes(ANTIGA)
    await ambiente.capa("nova.png", dados)

    with pytest.raises(SemCapa) as recusa:
        await _enviar_corte()

    assert "capa atual deste corte" in str(recusa.value)
    assert motivo in str(recusa.value)
    assert (ambiente.canal.subidos, ambiente.canal.capas) == (0, [])


@pytest.mark.asyncio
async def test_a_capa_removida_nao_volta_pela_copia_antiga(ambiente: Ambiente) -> None:
    ambiente.do_pacote.write_bytes(ANTIGA)

    with pytest.raises(SemCapa, match="não tem capa"):
        await _enviar_corte()

    assert ambiente.canal.subidos == 0


@pytest.mark.asyncio
async def test_forcado_vai_sem_capa_e_nao_com_a_antiga(ambiente: Ambiente) -> None:
    ambiente.do_pacote.write_bytes(ANTIGA)
    await ambiente.capa("nova.png", None)

    resultado = await _enviar_corte(sem_capa=True)

    assert resultado["status"] == "ok", resultado
    assert (ambiente.canal.subidos, ambiente.canal.capas) == (1, [])
    assert await ambiente.forcados() == ["youtube"]


@pytest.mark.asyncio
async def test_a_capa_que_some_entre_a_conferencia_e_o_envio_tambem_recusa(
    ambiente: Ambiente, monkeypatch: pytest.MonkeyPatch
) -> None:
    ambiente.do_pacote.write_bytes(ANTIGA)
    await ambiente.capa("nova.png", NOVA)
    validar = validacao_publicacao.ValidacaoPublicacaoService.validar

    async def _validar_e_apagar(corte_id: str) -> dict:
        relatorio = await validar(corte_id)
        (ambiente.projeto / "nova.png").unlink()
        return relatorio

    monkeypatch.setattr(youtube.ValidacaoPublicacaoService, "validar", _validar_e_apagar)

    with pytest.raises(SemCapa, match="não está mais no disco"):
        await _enviar_corte()
    assert ambiente.canal.subidos == 0


@pytest.mark.asyncio
async def test_no_lote_a_fila_mostra_o_motivo_da_capa(
    ambiente: Ambiente, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ExportService, "_fila_youtube", {})
    monkeypatch.setattr(ExportService, "_motivos_youtube", {})
    monkeypatch.setattr(ExportService, "_bulk_upload_sem", None)
    monkeypatch.setattr(agenda_youtube_em_voo, "_reservas", {})
    ambiente.do_pacote.write_bytes(ANTIGA)
    await ambiente.capa("nova.png", None)

    await ExportService._run_youtube_upload_queue("p1", [("c1", None)], cleanup_delay=None)

    (job,) = jobs_globais._jobs_youtube()
    assert job.estado == "erro"
    assert "não está mais no disco" in job.erro
    assert ambiente.canal.subidos == 0


@pytest.mark.asyncio
async def test_o_short_leva_a_capa_atual(ambiente: Ambiente) -> None:
    await ambiente.capa("nova.png", NOVA)
    contexto = await publicacao_destinos.montar_contexto("s1")

    await publicacao_destinos.publicar_avulso(Plataforma.YOUTUBE_SHORTS, contexto)

    assert ambiente.canal.capas == [NOVA]


@pytest.mark.asyncio
@ILEGIVEIS
async def test_o_short_com_a_capa_ilegivel_nao_sobe_e_diz_por_que(
    ambiente: Ambiente, dados: bytes | None, motivo: str
) -> None:
    await ambiente.capa("nova.png", dados)
    contexto = await publicacao_destinos.montar_contexto("s1")

    with pytest.raises(SemCapa) as recusa:
        await publicacao_destinos.publicar_avulso(Plataforma.YOUTUBE_SHORTS, contexto)
    assert "capa atual deste short" in str(recusa.value)
    assert motivo in str(recusa.value)
    assert ambiente.canal.subidos == 0

    await publicacao_destinos.publicar_avulso(Plataforma.YOUTUBE_SHORTS, contexto, sem_capa=True)
    assert (ambiente.canal.subidos, ambiente.canal.capas) == (1, [])
    assert await ambiente.forcados() == ["youtube_shorts"]


@pytest.mark.asyncio
async def test_no_lote_de_shorts_a_capa_ilegivel_pula_o_item_com_o_motivo(
    ambiente: Ambiente, monkeypatch: pytest.MonkeyPatch
) -> None:
    raias: list = []
    monkeypatch.setattr(
        publicacao_lote, "fire_and_forget", lambda coro, name="": raias.append(coro)
    )
    monkeypatch.setattr(publicacao_lote, "_lote_atual", None)
    monkeypatch.setitem(
        publicacao_destinos._REGISTRO, Plataforma.YOUTUBE_SHORTS, DestinoYouTubeShorts()
    )
    await ambiente.capa("nova.png", b"isto nao e imagem")

    lote = await publicacao_lote.criar(
        alvos=[("short", "s1")], plataformas=[Plataforma.YOUTUBE_SHORTS]
    )
    for raia in raias:
        await raia

    assert lote.itens[0].estado is EstadoItem.PULADO
    assert "capa atual deste short" in lote.itens[0].detalhe
    assert ambiente.canal.subidos == 0
