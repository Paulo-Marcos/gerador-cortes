"""A capa fica pronta, já reduzida, antes de o vídeo subir; depois, só vira aviso (RN-51).

O YouTube recebe vídeo e capa em duas chamadas. O que falhar depois da primeira não pode
deixar o item como erro: o vídeo já está no canal, e repetir o publicaria de novo.
"""

from __future__ import annotations

import asyncio
import io
import random
from pathlib import Path

import pytest
from app.domain.publicacao.publicacao import Plataforma
from app.domain.publicacao.ritmo_publicacao import EstadoItem
from app.domain.publicacao.trava_de_capa import SemCapa
from app.infrastructure.imagem.thumbnail_encode import LIMITE_YOUTUBE_BYTES
from app.models import Corte, PublicacaoShort
from app.services import (
    agenda_youtube_em_voo,
    capa_do_envio,
    jobs_globais,
    publicacao_destinos,
    publicacao_lote,
    registro_do_lote,
    youtube,
)
from app.services.destinos_shorts import DestinoManual, DestinoYouTubeShorts
from app.services.export import ExportService
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tests.services.test_capa_atual_no_youtube import NOVA, Ambiente, ambiente  # noqa: F401


def _com_grao(largura: int, altura: int) -> bytes:
    """Uma imagem íntegra que comprime mal, como a capa com muito grão."""
    pontos = random.Random(7).randbytes(largura * altura * 3)
    saida = io.BytesIO()
    Image.frombytes("RGB", (largura, altura), pontos).save(saida, "PNG", compress_level=1)
    return saida.getvalue()


@pytest.fixture(scope="module")
def pesada() -> bytes:
    dados = _com_grao(1672, 941)
    assert len(dados) > LIMITE_YOUTUBE_BYTES
    return dados


@pytest.fixture
def raias(monkeypatch: pytest.MonkeyPatch) -> list:
    disparadas: list = []
    monkeypatch.setattr(
        publicacao_lote, "fire_and_forget", lambda coro, name="": disparadas.append(coro)
    )
    monkeypatch.setattr(publicacao_lote, "_lote_atual", None)
    monkeypatch.setitem(
        publicacao_destinos._REGISTRO, Plataforma.YOUTUBE_SHORTS, DestinoYouTubeShorts()
    )
    return disparadas


async def _corte_sozinho(_raias: list, sem_capa: bool = False) -> None:
    resultado = await youtube.YouTubeService.upload_video("c1", sem_capa=sem_capa)
    assert resultado["status"] == "ok"


async def _short_sozinho(_raias: list, sem_capa: bool = False) -> None:
    contexto = await publicacao_destinos.montar_contexto("s1")
    await publicacao_destinos.publicar_avulso(
        Plataforma.YOUTUBE_SHORTS, contexto, sem_capa=sem_capa
    )


async def _short_no_lote(raias: list) -> None:
    lote = await publicacao_lote.criar(
        alvos=[("short", "s1")], plataformas=[Plataforma.YOUTUBE_SHORTS]
    )
    for raia in raias:
        await raia
    assert lote.itens[0].estado is EstadoItem.PUBLICADO, lote.itens[0].detalhe


@pytest.mark.asyncio
@pytest.mark.parametrize("enviar", [_corte_sozinho, _short_sozinho, _short_no_lote])
async def test_a_capa_pesada_vai_reduzida(
    ambiente: Ambiente,  # noqa: F811
    raias: list,
    pesada: bytes,
    enviar,
) -> None:
    await ambiente.capa("pesada.png", pesada)

    await enviar(raias)

    (enviada,) = ambiente.canal.capas
    assert ambiente.canal.subidos == 1
    assert len(enviada) <= LIMITE_YOUTUBE_BYTES
    with Image.open(io.BytesIO(enviada)) as imagem:
        imagem.load()
        assert (imagem.format, imagem.size) == ("JPEG", (1672, 941))


@pytest.mark.asyncio
@pytest.mark.parametrize("enviar", [_corte_sozinho, _short_sozinho])
async def test_se_a_reducao_falha_recusa_antes_de_subir_e_diz_por_que(
    ambiente: Ambiente,  # noqa: F811
    raias: list,
    monkeypatch: pytest.MonkeyPatch,
    enviar,
) -> None:
    def _quebrar(_dados: bytes):
        raise OSError("broken data stream when writing image file")

    monkeypatch.setattr(capa_do_envio, "preparar_para_youtube", _quebrar)
    await ambiente.capa("nova.png", NOVA)

    with pytest.raises(SemCapa, match="não pôde ser reduzida"):
        await enviar(raias)
    assert ambiente.canal.subidos == 0

    await enviar(raias, sem_capa=True)
    assert (ambiente.canal.subidos, ambiente.canal.capas) == (1, [])


@pytest.mark.asyncio
@pytest.mark.parametrize("enviar", [_corte_sozinho, _short_sozinho])
async def test_a_imagem_pela_metade_nao_vai(
    ambiente: Ambiente,  # noqa: F811
    raias: list,
    enviar,
) -> None:
    inteira = _com_grao(64, 36)
    await ambiente.capa("metade.png", inteira[: len(inteira) // 2])

    with pytest.raises(SemCapa, match="não é uma imagem inteira"):
        await enviar(raias)
    assert ambiente.canal.subidos == 0


@pytest.mark.asyncio
async def test_o_short_leva_a_capa_lida_antes_do_upload(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Regravada ou apagada durante o upload, a capa que vai é a que foi conferida."""
    await ambiente.capa("nova.png", NOVA)
    enviar = DestinoYouTubeShorts._enviar

    async def _subir_e_apagar(self, creds, pacote):
        video_id = await enviar(self, creds, pacote)
        (ambiente.projeto / "nova.png").unlink()
        return video_id

    monkeypatch.setattr(DestinoYouTubeShorts, "_enviar", _subir_e_apagar)

    await _short_sozinho([])

    assert ambiente.canal.capas == [NOVA]


@pytest.mark.asyncio
async def test_a_capa_do_short_que_some_depois_da_conferencia_recusa(
    ambiente: Ambiente,  # noqa: F811
) -> None:
    await ambiente.capa("nova.png", NOVA)
    contexto = await publicacao_destinos.montar_contexto("s1")
    destino = DestinoYouTubeShorts()
    pacote = await publicacao_destinos.preparar_envio(destino, contexto)
    (ambiente.projeto / "nova.png").unlink()

    with pytest.raises(SemCapa, match="não está mais no disco"):
        await destino.publicar(pacote)
    assert ambiente.canal.subidos == 0


@pytest.fixture
def api_da_capa_fora(ambiente: Ambiente, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    def _recusar(**_pedido):
        raise RuntimeError("canal sem permissão de capa")

    monkeypatch.setattr(ambiente.canal, "set", _recusar)


@pytest.mark.asyncio
async def test_corte_no_ar_sem_a_capa_fica_publicado_e_avisa(
    ambiente: Ambiente,  # noqa: F811
    api_da_capa_fora: None,
) -> None:
    await ambiente.capa("nova.png", NOVA)

    resultado = await youtube.YouTubeService.upload_video("c1")

    assert resultado["status"] == "ok"
    assert "a capa não entrou (canal sem permissão de capa)" in resultado["mensagem"]
    async with ambiente.fabrica() as db:
        assert (await db.get(Corte, "c1")).youtube_video_id == "vid1"
    await youtube.YouTubeService.upload_video("c1")
    assert ambiente.canal.subidos == 1, "repetir não pode publicar de novo"


@pytest.mark.asyncio
async def test_corte_com_a_capa_no_ar_nao_traz_aviso(ambiente: Ambiente) -> None:  # noqa: F811
    await ambiente.capa("nova.png", NOVA)

    assert "mensagem" not in await youtube.YouTubeService.upload_video("c1")


@pytest.mark.asyncio
async def test_no_lote_o_corte_fica_concluido_e_a_fila_diz_que_a_capa_nao_entrou(
    ambiente: Ambiente,  # noqa: F811
    api_da_capa_fora: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ExportService, "_fila_youtube", {})
    monkeypatch.setattr(ExportService, "_motivos_youtube", {})
    monkeypatch.setattr(ExportService, "_bulk_upload_sem", None)
    monkeypatch.setattr(agenda_youtube_em_voo, "_reservas", {})
    await ambiente.capa("nova.png", NOVA)

    await ExportService._run_youtube_upload_queue("p1", [("c1", None)], cleanup_delay=None)

    (job,) = jobs_globais._jobs_youtube()
    assert (job.estado, job.erro) == ("concluido", "")
    assert job.etapa.startswith("Publicado")
    assert "a capa não entrou" in job.etapa


@pytest.mark.asyncio
async def test_no_lote_de_shorts_o_item_fica_publicado_com_o_aviso(
    ambiente: Ambiente,  # noqa: F811
    raias: list,
    api_da_capa_fora: None,
) -> None:
    await ambiente.capa("nova.png", NOVA)

    lote = await publicacao_lote.criar(
        alvos=[("short", "s1")], plataformas=[Plataforma.YOUTUBE_SHORTS]
    )
    for raia in raias:
        await raia

    assert lote.itens[0].estado is EstadoItem.PUBLICADO
    assert "a capa não entrou" in lote.itens[0].detalhe


async def _id_gravado(ambiente: Ambiente) -> str | None:  # noqa: F811
    async with ambiente.fabrica() as db:
        return (await db.get(Corte, "c1")).youtube_video_id


def _falhar(*_a, **_k):
    raise RuntimeError("cota esgotada")


PASSOS_DEPOIS_DO_ENVIO = pytest.mark.parametrize(
    ("onde", "nome", "falta", "saida"),
    [
        (youtube.YouTubeService, "_obter_ou_criar_playlist", "playlist da live", "YouTube Studio"),
        (Path, "write_text", "número do corte", "não depende dele"),
        (youtube.MediaRetentionService, "aplicar_apos_upload", "limpeza", "limpeza da live"),
    ],
    ids=["playlist", "marcador", "limpeza"],
)


@pytest.mark.asyncio
@PASSOS_DEPOIS_DO_ENVIO
async def test_o_passo_que_falha_depois_do_envio_e_aviso_e_nao_republica(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    onde: type,
    nome: str,
    falta: str,
    saida: str,
) -> None:
    await ambiente.capa("nova.png", NOVA)
    with monkeypatch.context() as remendo:
        remendo.setattr(onde, nome, staticmethod(_falhar))
        resultado = await youtube.YouTubeService.upload_video("c1", scheduled_at="2027-01-01")

    assert resultado["status"] == "ok", resultado
    for trecho in ("O corte subiu, mas", falta, "(cota esgotada)", saida):
        assert trecho in resultado["mensagem"]
    async with ambiente.fabrica() as db:
        gravado = await db.get(Corte, "c1")
    assert (gravado.youtube_video_id, gravado.youtube_scheduled_at) == ("vid1", "2027-01-01")
    await youtube.YouTubeService.upload_video("c1")
    assert ambiente.canal.subidos == 1, "repetir não pode publicar de novo"


@pytest.mark.asyncio
async def test_o_id_do_corte_e_gravado_antes_da_capa_e_da_playlist(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O app fechado no meio desses passos não pode perder o que já está no canal."""
    await ambiente.capa("nova.png", NOVA)
    gravados: list[str | None] = []
    laco = asyncio.get_running_loop()

    def _espiar(*_a, **_k) -> None:
        espera = asyncio.run_coroutine_threadsafe(_id_gravado(ambiente), laco)
        gravados.append(espera.result(timeout=10))

    monkeypatch.setattr(youtube.youtube_api, "definir_capa", _espiar)
    monkeypatch.setattr(youtube.YouTubeService, "_obter_ou_criar_playlist", staticmethod(_espiar))

    await _corte_sozinho([])

    assert gravados == ["vid1", "vid1"]


@pytest.mark.asyncio
async def test_se_o_app_nao_grava_o_link_ele_vem_no_aviso(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await ambiente.capa("nova.png", NOVA)
    commit = AsyncSession.commit

    async def _travar(sessao: AsyncSession) -> None:
        if any(isinstance(linha, Corte) for linha in sessao.dirty):
            raise RuntimeError("database is locked")
        await commit(sessao)

    monkeypatch.setattr(AsyncSession, "commit", _travar)

    resultado = await youtube.YouTubeService.upload_video("c1")

    assert resultado["status"] == "ok"
    assert "https://youtu.be/vid1" in resultado["mensagem"]
    assert "Informar a URL publicada" in resultado["mensagem"]


async def _short_gravado(ambiente: Ambiente) -> tuple[str, str]:  # noqa: F811
    async with ambiente.fabrica() as db:
        linha = await db.scalar(select(PublicacaoShort))
        return (linha.estado, linha.url) if linha else ("", "")


@pytest.mark.asyncio
@pytest.mark.parametrize("enviar", [_short_sozinho, _short_no_lote])
async def test_o_short_e_gravado_como_publicado_antes_da_capa(
    ambiente: Ambiente,  # noqa: F811
    raias: list,
    monkeypatch: pytest.MonkeyPatch,
    enviar,
) -> None:
    await ambiente.capa("nova.png", NOVA)
    gravados: list[tuple[str, str]] = []
    laco = asyncio.get_running_loop()

    def _espiar(*_a) -> None:
        espera = asyncio.run_coroutine_threadsafe(_short_gravado(ambiente), laco)
        gravados.append(espera.result(timeout=10))

    monkeypatch.setattr(DestinoYouTubeShorts, "_subir_capa", staticmethod(_espiar))

    await enviar(raias)

    assert gravados == [("publicado", "https://youtu.be/vid1")]


@pytest.mark.asyncio
async def test_o_lote_nao_termina_enquanto_a_capa_do_ultimo_short_sobe(
    ambiente: Ambiente,  # noqa: F811
    raias: list,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A tela para de consultar no fim do lote: terminado cedo, o aviso não chegaria a ela."""
    await ambiente.capa("nova.png", NOVA)
    terminou: list[bool] = []

    def _recusar(*_a) -> None:
        terminou.append(publicacao_lote.lote_atual().terminou)
        raise RuntimeError("sem permissão")

    monkeypatch.setattr(DestinoYouTubeShorts, "_subir_capa", staticmethod(_recusar))

    await _short_no_lote(raias)

    lote = publicacao_lote.lote_atual()
    assert terminou == [False]
    assert lote.terminou
    assert "a capa não entrou" in lote.itens[0].detalhe


@pytest.mark.asyncio
async def test_cada_envio_avulso_do_short_grava_so_a_sua_linha(
    ambiente: Ambiente,  # noqa: F811
    raias: list,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await ambiente.capa("nova.png", NOVA)
    async with ambiente.fabrica() as db, db.begin():
        for registro in ("velha1", "velha2"):
            db.add(
                PublicacaoShort(
                    id=registro, alvo_id="s1", plataforma="youtube_shorts", estado="erro"
                )
            )

    await _short_sozinho(raias)
    assert await registro_do_lote.publicados_hoje(Plataforma.YOUTUBE_SHORTS) == 1

    monkeypatch.setattr(ambiente.canal, "next_chunk", lambda **_k: (None, {"id": "vid2"}))
    await _short_sozinho(raias)

    async with ambiente.fabrica() as db:
        publicadas = await db.scalars(
            select(PublicacaoShort).where(PublicacaoShort.publicado_em.is_not(None))
        )
        dados = {(li.url, li.estado, li.modo, li.alvo_tipo) for li in publicadas}
    assert dados == {
        ("https://youtu.be/vid1", "publicado", "api", "short"),
        ("https://youtu.be/vid2", "publicado", "api", "short"),
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("republicar", [False, True])
async def test_o_short_enviado_sozinho_com_o_lote_rodando_nao_sobe_de_novo(
    ambiente: Ambiente,  # noqa: F811
    raias: list,
    republicar: bool,
) -> None:
    await ambiente.capa("nova.png", NOVA)
    lote = await publicacao_lote.criar(
        alvos=[("short", "s1")],
        plataformas=[Plataforma.YOUTUBE_SHORTS],
        opcoes=publicacao_lote.OpcoesDoLote(republicar=republicar),
    )
    await _short_sozinho(raias)
    for raia in raias:
        await raia

    esperado = EstadoItem.PUBLICADO if republicar else EstadoItem.PULADO
    assert lote.itens[0].estado is esperado
    assert ambiente.canal.subidos == (2 if republicar else 1)


@pytest.mark.asyncio
async def test_preparar_o_pacote_manual_nao_conta_como_publicado(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await ambiente.capa("nova.png", NOVA)
    monkeypatch.setitem(
        publicacao_destinos._REGISTRO, Plataforma.TIKTOK, DestinoManual(Plataforma.TIKTOK)
    )

    contexto = await publicacao_destinos.montar_contexto("s1")
    await publicacao_destinos.publicar_avulso(Plataforma.TIKTOK, contexto)

    assert await _short_gravado(ambiente) == ("", "")


@pytest.mark.asyncio
async def test_o_corte_entra_na_playlist_e_a_limpeza_fica_gravada(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await ambiente.capa("nova.png", NOVA)
    na_playlist: list[dict] = []
    inserir = ambiente.canal.insert

    def _anotar(**pedido):
        if "resourceId" in pedido.get("body", {}).get("snippet", {}):
            na_playlist.append(pedido["body"]["snippet"])
        return inserir(**pedido)

    class _Relatorio:
        def to_dict(self) -> dict:
            return {"liberado": 1}

    def _limpar(corte: Corte) -> _Relatorio:
        corte.arquivo_clip_path = "sem-o-bruto"
        return _Relatorio()

    monkeypatch.setattr(ambiente.canal, "insert", _anotar)
    monkeypatch.setattr(
        youtube.YouTubeService, "_obter_ou_criar_playlist", staticmethod(lambda *_a: "PL1")
    )
    monkeypatch.setattr(youtube.MediaRetentionService, "aplicar_apos_upload", staticmethod(_limpar))

    resultado = await youtube.YouTubeService.upload_video("c1")

    assert na_playlist == [
        {"playlistId": "PL1", "resourceId": {"kind": "youtube#video", "videoId": "vid1"}}
    ]
    assert resultado["retencao_arquivos"] == {"liberado": 1}
    async with ambiente.fabrica() as db:
        assert (await db.get(Corte, "c1")).arquivo_clip_path == "sem-o-bruto"


@pytest.mark.asyncio
async def test_o_short_enviado_sozinho_nao_sobe_de_novo_no_lote(
    ambiente: Ambiente,  # noqa: F811
    raias: list,
) -> None:
    await ambiente.capa("nova.png", NOVA)
    await _short_sozinho(raias)

    lote = await publicacao_lote.criar(
        alvos=[("short", "s1")], plataformas=[Plataforma.YOUTUBE_SHORTS]
    )
    for raia in raias:
        await raia

    assert lote.itens[0].estado is EstadoItem.PULADO
    assert ambiente.canal.subidos == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("no_lote", [False, True], ids=["sozinho", "no_lote"])
async def test_se_o_app_nao_grava_o_short_ele_segue_publicado_com_o_link_no_aviso(
    ambiente: Ambiente,  # noqa: F811
    raias: list,
    monkeypatch: pytest.MonkeyPatch,
    no_lote: bool,
) -> None:
    await ambiente.capa("nova.png", NOVA)
    commit = AsyncSession.commit

    async def _travar(sessao: AsyncSession) -> None:
        linhas = [*sessao.dirty, *sessao.new]
        if any(isinstance(li, PublicacaoShort) and li.estado == "publicado" for li in linhas):
            raise RuntimeError("database is locked")
        await commit(sessao)

    monkeypatch.setattr(AsyncSession, "commit", _travar)

    if no_lote:
        lote = await publicacao_lote.criar(
            alvos=[("short", "s1")], plataformas=[Plataforma.YOUTUBE_SHORTS]
        )
        for raia in raias:
            await raia
        assert lote.itens[0].estado is EstadoItem.PUBLICADO
        aviso = lote.itens[0].detalhe
    else:
        contexto = await publicacao_destinos.montar_contexto("s1")
        resultado = await publicacao_destinos.publicar_avulso(Plataforma.YOUTUBE_SHORTS, contexto)
        (aviso,) = resultado["avisos"]

    for trecho in ("o app não gravou o link", "Não envie de novo", "https://youtu.be/vid1"):
        assert aviso.count(trecho) == 1, aviso
