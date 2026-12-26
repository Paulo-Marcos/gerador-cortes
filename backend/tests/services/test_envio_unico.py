"""RN-67: um envio por vez para cada vídeo, e o interrompido espera o operador conferir.

O YouTube pode ter recebido o vídeo sem o app saber: porque outro caminho o está enviando,
porque o app fechou no meio ou porque a conexão caiu. Nos três, enviar de novo é publicar
em dobro.
"""

from __future__ import annotations

import asyncio
from datetime import datetime

import httplib2
import httpx
import pytest
from app.domain.compartilhado.erros import PedidoInvalido
from app.domain.publicacao.envio import EnvioIncerto, EnvioNaoLiberado
from app.domain.publicacao.publicacao import ModoPublicacao, Plataforma
from app.domain.publicacao.ritmo_publicacao import EstadoItem
from app.infrastructure import instagram_graph
from app.models import Corte, MetadadoShort, PublicacaoShort, Short
from app.services import (
    envio_unico,
    instagram_api,
    pendencias_de_publicacao,
    publicacao_destinos,
    publicacao_lote,
    youtube,
)
from app.services.destinos_shorts import DestinoYouTubeShorts
from app.services.export import ExportService
from app.services.liberacao_publicacao import liberar_publicacao
from fastapi import HTTPException
from googleapiclient.errors import HttpError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tests.services.test_capa_atual_no_youtube import NOVA, Ambiente, ambiente  # noqa: F401

SHORTS = Plataforma.YOUTUBE_SHORTS


@pytest.fixture(autouse=True)
def limpo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(publicacao_lote, "_lote_atual", None)
    monkeypatch.setattr(ExportService, "_fila_youtube", {})
    monkeypatch.setattr(ExportService, "_motivos_youtube", {})
    monkeypatch.setattr(ExportService, "_bulk_upload_sem", None)
    monkeypatch.setitem(publicacao_destinos._REGISTRO, SHORTS, DestinoYouTubeShorts())


async def _corte_avulso(ambiente: Ambiente) -> dict:  # noqa: F811
    from app.routers.export import upload_to_youtube

    async with ambiente.fabrica() as db:
        return await upload_to_youtube("c1", None, db)


async def _recusa_do_corte(ambiente: Ambiente) -> str:  # noqa: F811
    with pytest.raises(HTTPException) as falha:
        await _corte_avulso(ambiente)
    return falha.value.detail


async def _corte_no_lote(_ambiente: Ambiente) -> str:  # noqa: F811
    await ExportService._run_youtube_upload_queue("p1", [("c1", None)], cleanup_delay=None)
    return ExportService._motivos_youtube.get("p1", {}).get("c1", "")


async def _short_avulso(_ambiente: Ambiente) -> dict:  # noqa: F811
    contexto = await publicacao_destinos.montar_contexto("s1")
    return await publicacao_destinos.publicar_avulso(SHORTS, contexto)


async def _short_no_lote(monkeypatch: pytest.MonkeyPatch):
    raias: list = []
    monkeypatch.setattr(publicacao_lote, "fire_and_forget", lambda c, name="": raias.append(c))
    lote = await publicacao_lote.criar(alvos=[("short", "s1")], plataformas=[SHORTS])
    for raia in raias:
        await raia
    return lote.itens[0]


async def _linhas(ambiente: Ambiente) -> list[PublicacaoShort]:  # noqa: F811
    async with ambiente.fabrica() as db:
        return list(await db.scalars(select(PublicacaoShort)))


async def _interrompido_na_tela(ambiente: Ambiente) -> bool:  # noqa: F811
    from app.routers.export import status_export

    async with ambiente.fabrica() as db, db.begin():
        (await db.get(Corte, "c1")).status = "aprovado"
    async with ambiente.fabrica() as db:
        (corte,) = (await status_export("p1", db))["cortes"]
    return corte["youtube_envio_interrompido"]


class _Preso:
    """Um upload que só termina quando o teste manda."""

    def __init__(self, ambiente: Ambiente, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
        import threading

        self.comecou = threading.Event()
        self.solta = threading.Event()

        def _esperar(**_k):
            self.comecou.set()
            assert self.solta.wait(10)
            return None, {"id": "vid1"}

        monkeypatch.setattr(ambiente.canal, "next_chunk", _esperar)

    async def ate_comecar(self) -> None:
        assert await asyncio.to_thread(self.comecou.wait, 10)


@pytest.mark.asyncio
async def test_corte_que_ja_esta_subindo_nao_sobe_por_outro_caminho(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await ambiente.capa("nova.png", NOVA)
    preso = _Preso(ambiente, monkeypatch)
    primeiro = asyncio.create_task(_corte_avulso(ambiente))
    await preso.ate_comecar()

    motivo = await _corte_no_lote(ambiente)
    assert "já está subindo" in await _recusa_do_corte(ambiente)
    assert not await _interrompido_na_tela(ambiente), "subindo não é interrompido"
    preso.solta.set()

    assert (await primeiro)["status"] == "ok"
    assert "já está subindo" in motivo
    assert ExportService._fila_youtube["p1"]["c1"] == "erro"
    assert ambiente.canal.subidos == 1


@pytest.mark.asyncio
async def test_short_que_ja_esta_subindo_nao_sobe_por_outro_caminho(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await ambiente.capa("nova.png", NOVA)
    preso = _Preso(ambiente, monkeypatch)
    primeiro = asyncio.create_task(_short_avulso(ambiente))
    await preso.ate_comecar()

    item = await _short_no_lote(monkeypatch)
    with pytest.raises(EnvioNaoLiberado, match="já está subindo"):
        await _short_avulso(ambiente)
    pendencias = await pendencias_de_publicacao.listar()
    preso.solta.set()
    await primeiro

    assert item.estado is EstadoItem.PULADO
    assert "já está subindo" in item.detalhe
    assert pendencias["vivas"] == [], "o que está subindo não é pendência"
    assert ambiente.canal.subidos == 1


async def _fechar_no_meio(enviar, ambiente, monkeypatch) -> None:  # noqa: F811
    """O app encerra: a tarefa é cancelada, e a memória some com o processo."""
    with monkeypatch.context() as remendo:
        preso = _Preso(ambiente, remendo)
        tarefa = asyncio.create_task(enviar(ambiente))
        await preso.ate_comecar()
        tarefa.cancel()
        with pytest.raises(asyncio.CancelledError):
            await tarefa
        preso.solta.set()
    envio_unico._subindo.clear()


@pytest.mark.asyncio
@pytest.mark.parametrize("enviar", [_corte_avulso, _corte_no_lote])
@pytest.mark.parametrize("saida", ["liberar", "informar a URL"])
async def test_corte_interrompido_espera_o_operador(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    enviar,
    saida: str,
) -> None:
    await ambiente.capa("nova.png", NOVA)
    await _fechar_no_meio(enviar, ambiente, monkeypatch)

    assert await _interrompido_na_tela(ambiente)
    assert "interrompido" in await _recusa_do_corte(ambiente)
    assert "interrompido" in await _corte_no_lote(ambiente)
    assert ambiente.canal.subidos == 1

    if saida == "liberar":
        assert (await liberar_publicacao("c1", "youtube"))["liberado"]
        assert not await _interrompido_na_tela(ambiente)
        assert (await _corte_avulso(ambiente))["status"] == "ok"
        assert ambiente.canal.subidos == 2
    else:
        achado = {"status": "ok", "video_id": "vid1", "url": "https://youtu.be/vid1"}
        monkeypatch.setattr(
            youtube.YouTubeService, "_verificar_video_do_canal", staticmethod(lambda _id: achado)
        )
        url = "https://youtu.be/abcdefghijk"
        marcado = await youtube.YouTubeService.marcar_corte_publicado("c1", url)
        assert marcado["status"] == "ok"
    assert not await _interrompido_na_tela(ambiente)


@pytest.mark.asyncio
async def test_short_avulso_interrompido_aparece_na_fila_e_so_repete_dispensado(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await ambiente.capa("nova.png", NOVA)
    await _fechar_no_meio(_short_avulso, ambiente, monkeypatch)

    (pendencia,) = (await pendencias_de_publicacao.listar())["vivas"]
    assert pendencia["estado"] == "preparando"
    with pytest.raises(EnvioNaoLiberado, match="interrompido.*Fila"):
        await _short_avulso(ambiente)
    item = await _short_no_lote(monkeypatch)
    assert (item.estado, "interrompido" in item.detalhe) == (EstadoItem.PULADO, True)
    assert ambiente.canal.subidos == 1

    await pendencias_de_publicacao.dispensar(pendencia["id"])
    await _short_avulso(ambiente)
    assert ambiente.canal.subidos == 2


@pytest.mark.asyncio
async def test_short_confirmado_na_fila_deixa_de_ser_interrompido(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await ambiente.capa("nova.png", NOVA)
    await _fechar_no_meio(_short_avulso, ambiente, monkeypatch)

    await publicacao_lote.confirmar("s1", SHORTS)

    assert (await pendencias_de_publicacao.listar())["vivas"] == []
    assert (await _short_no_lote(monkeypatch)).detalhe == "ja publicado antes"


@pytest.mark.asyncio
async def test_linha_interrompida_de_antes_de_uma_publicacao_nao_trava(
    ambiente: Ambiente,  # noqa: F811
) -> None:
    await ambiente.capa("nova.png", NOVA)
    async with ambiente.fabrica() as db, db.begin():
        comum = {"alvo_id": "s1", "plataforma": SHORTS.value, "modo": "api"}
        db.add(
            PublicacaoShort(
                id="velha", estado="preparando", criado_em=datetime(2026, 1, 1), **comum
            )
        )
        db.add(
            PublicacaoShort(
                id="depois", estado="publicado", publicado_em=datetime(2026, 1, 2), **comum
            )
        )

    assert (await _short_avulso(ambiente))["video_id"] == "vid1"


@pytest.mark.asyncio
async def test_dispensar_a_linha_que_a_fila_mostra_solta_a_interrompida_atras_dela(
    ambiente: Ambiente,  # noqa: F811
) -> None:
    """A Fila mostra só a linha mais nova do vídeo; a outra não pode prendê-lo para sempre."""
    await ambiente.capa("nova.png", NOVA)
    comum = {"alvo_tipo": "short", "alvo_id": "s1", "plataforma": SHORTS.value, "modo": "api"}
    async with ambiente.fabrica() as db, db.begin():
        for dia, id_, estado in ((1, "velha", "preparando"), (2, "nova", "aguardando")):
            db.add(
                PublicacaoShort(id=id_, estado=estado, criado_em=datetime(2026, 1, dia), **comum)
            )
    with pytest.raises(EnvioNaoLiberado):
        await _short_avulso(ambiente)

    await pendencias_de_publicacao.dispensar("nova")

    assert (await _short_avulso(ambiente))["video_id"] == "vid1"


def _recusa(status: int) -> HttpError:
    return HttpError(httplib2.Response({"status": status}), b'{"error": {"message": "nao"}}')


CLARAS = [_recusa(400), _recusa(403)]
AMBIGUAS = [ConnectionResetError("caiu"), TimeoutError("demorou"), _recusa(503), _recusa(408)]


def _falhar_com(ambiente, monkeypatch, erro, sessao="https://sessao") -> None:  # noqa: F811
    """`sessao` é o `resumable_uri`: preenchido, o vídeo já começou a sair daqui."""

    def _next_chunk(**_k):
        raise erro

    monkeypatch.setattr(ambiente.canal, "resumable_uri", sessao, raising=False)
    monkeypatch.setattr(ambiente.canal, "next_chunk", _next_chunk)


@pytest.mark.asyncio
@pytest.mark.parametrize("erro", [*CLARAS, *AMBIGUAS], ids=repr)
async def test_no_corte_so_a_queda_no_envio_vira_interrompido(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    erro: Exception,
) -> None:
    await ambiente.capa("nova.png", NOVA)
    _falhar_com(ambiente, monkeypatch, erro)

    motivo = await _recusa_do_corte(ambiente)

    ambiguo = erro in AMBIGUAS
    assert await _interrompido_na_tela(ambiente) is ambiguo
    assert ("pode ter recebido" in motivo) is ambiguo


@pytest.mark.asyncio
async def test_no_lote_de_cortes_a_queda_no_envio_diz_o_motivo(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await ambiente.capa("nova.png", NOVA)
    _falhar_com(ambiente, monkeypatch, ConnectionResetError("caiu"))

    assert "pode ter recebido" in await _corte_no_lote(ambiente)


@pytest.mark.asyncio
@pytest.mark.parametrize("erro", [CLARAS[0], AMBIGUAS[0]], ids=["recusa", "queda"])
@pytest.mark.parametrize("no_lote", [False, True], ids=["sozinho", "no_lote"])
async def test_no_short_so_a_queda_no_envio_pede_para_conferir(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    erro: Exception,
    no_lote: bool,
) -> None:
    await ambiente.capa("nova.png", NOVA)
    _falhar_com(ambiente, monkeypatch, erro)
    ambiguo = erro in AMBIGUAS

    if no_lote:
        item = await _short_no_lote(monkeypatch)
        assert item.estado is (EstadoItem.CONFERIR if ambiguo else EstadoItem.ERRO)
    else:
        with pytest.raises(EnvioIncerto if ambiguo else HttpError):
            await _short_avulso(ambiente)

    linhas = await _linhas(ambiente)
    if ambiguo:
        assert [li.estado for li in linhas] == ["conferir"]
        assert "pode ter recebido" in linhas[0].detalhe
        with pytest.raises(EnvioNaoLiberado):
            await _short_avulso(ambiente)
    else:
        assert [li.estado for li in linhas] == (["erro"] if no_lote else [])
        monkeypatch.setattr(ambiente.canal, "next_chunk", lambda **_k: (None, {"id": "vid1"}))
        assert (await _short_avulso(ambiente))["video_id"] == "vid1"


@pytest.mark.asyncio
async def test_antes_de_comecar_a_subir_a_falha_libera(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await ambiente.capa("nova.png", NOVA)

    def _sem_rede(*_a, **_k):
        raise ConnectionError("sem internet")

    monkeypatch.setattr(youtube, "build", _sem_rede)

    await _recusa_do_corte(ambiente)

    assert not await _interrompido_na_tela(ambiente)


@pytest.mark.asyncio
async def test_link_que_nao_se_gravou_deixa_o_corte_interrompido(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await ambiente.capa("nova.png", NOVA)

    async def _nao_gravou(self, passo, funcao, *args):
        if passo.falta == "o app não gravou o link":
            self.avisos.append(passo.saida)

    monkeypatch.setattr(youtube.passos.DepoisDoEnvio, "tentar", _nao_gravou)

    assert (await _corte_avulso(ambiente))["status"] == "ok"
    assert await _interrompido_na_tela(ambiente)


@pytest.mark.parametrize(
    ("resposta", "tipo"),
    [
        (httpx.ReadTimeout("demorou"), EnvioIncerto),
        (httpx.Response(502, text="fora"), EnvioIncerto),
        (httpx.Response(400, json={"error": {"message": "nao"}}), instagram_graph.ErroDoInstagram),
    ],
    ids=["tempo", "servidor", "recusa"],
)
def test_no_instagram_a_duvida_e_so_no_publicar(
    monkeypatch: pytest.MonkeyPatch, resposta, tipo
) -> None:
    def _post(_self, _url, **_k):
        if isinstance(resposta, Exception):
            raise resposta
        return resposta

    monkeypatch.setattr(httpx.Client, "post", _post)

    with pytest.raises(tipo) as falha:
        instagram_graph.publicar("t", "c", "k")
    assert isinstance(falha.value, EnvioIncerto) is (tipo is EnvioIncerto)


@pytest.mark.asyncio
async def test_nao_se_dispensa_o_que_esta_subindo(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await ambiente.capa("nova.png", NOVA)
    preso = _Preso(ambiente, monkeypatch)
    envio = asyncio.create_task(_short_avulso(ambiente))
    await preso.ate_comecar()
    (linha,) = await _linhas(ambiente)

    with pytest.raises(PedidoInvalido, match="subindo agora"):
        await pendencias_de_publicacao.dispensar(linha.id)
    preso.solta.set()
    await envio


@pytest.mark.asyncio
async def test_o_pacote_manual_nao_vira_envio(ambiente: Ambiente) -> None:  # noqa: F811
    async def _montar() -> dict:
        assert not envio_unico.esta_subindo("s1", SHORTS.value)
        return {"pasta": "x"}

    await envio_unico.do_item(
        "r1", "short", "s1", SHORTS, ModoPublicacao.MANUAL, _montar, envio_unico.pedido()
    )

    assert await _linhas(ambiente) == []


@pytest.mark.asyncio
async def test_o_conferir_do_robo_nao_trava_o_envio_pela_api(
    ambiente: Ambiente,  # noqa: F811
) -> None:
    await ambiente.capa("nova.png", NOVA)
    async with ambiente.fabrica() as db, db.begin():
        db.add(
            PublicacaoShort(
                id="robo",
                alvo_id="s1",
                plataforma=SHORTS.value,
                modo=ModoPublicacao.ASSISTIDO.value,
                estado="conferir",
            )
        )

    assert (await _short_avulso(ambiente))["video_id"] == "vid1"


@pytest.mark.asyncio
async def test_o_envio_incerto_nao_conta_como_erro_do_robo(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await ambiente.capa("nova.png", NOVA)
    _falhar_com(ambiente, monkeypatch, ConnectionResetError("caiu"))
    registrados: list = []

    async def _registrar(*args) -> None:
        registrados.append(args)

    monkeypatch.setattr(publicacao_destinos.erros_do_robo, "registrar", _registrar)

    with pytest.raises(EnvioIncerto):
        await _short_avulso(ambiente)

    assert registrados == []


def _publicar_durante_o_preparo(ambiente, monkeypatch) -> None:  # noqa: F811
    """O outro caminho publica enquanto este lê a capa: depois da conferência, antes da vez."""
    preparar = publicacao_destinos.preparar_envio
    ja_foi: list = []

    async def _preparar(*args, **kwargs):
        pacote = await preparar(*args, **kwargs)
        if not ja_foi:
            ja_foi.append(True)
            await _short_avulso(ambiente)
        return pacote

    monkeypatch.setattr(publicacao_destinos, "preparar_envio", _preparar)


@pytest.mark.asyncio
async def test_o_short_publicado_enquanto_o_lote_o_preparava_nao_sobe_de_novo(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await ambiente.capa("nova.png", NOVA)
    _publicar_durante_o_preparo(ambiente, monkeypatch)

    item = await _short_no_lote(monkeypatch)

    assert item.estado is EstadoItem.PULADO
    assert "acabou de ser publicado" in item.detalhe
    assert ambiente.canal.subidos == 1


@pytest.mark.asyncio
async def test_dois_envios_avulsos_juntos_sobem_uma_vez(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await ambiente.capa("nova.png", NOVA)
    _publicar_durante_o_preparo(ambiente, monkeypatch)

    with pytest.raises(EnvioNaoLiberado, match="acabou de ser publicado"):
        await _short_avulso(ambiente)

    assert ambiente.canal.subidos == 1


@pytest.mark.asyncio
async def test_o_avulso_que_termina_enquanto_o_outro_pedido_le_o_short_nao_se_repete(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A ordem conta desde a chegada do pedido, antes da primeira leitura do banco."""
    await ambiente.capa("nova.png", NOVA)
    ler_a_capa = publicacao_destinos._capa_gravada_do_short
    ja_foi: list = []

    async def _ler(*args):
        if not ja_foi:
            ja_foi.append(True)
            await _short_avulso(ambiente)
        return await ler_a_capa(*args)

    monkeypatch.setattr(publicacao_destinos, "_capa_gravada_do_short", _ler)

    with pytest.raises(EnvioNaoLiberado, match="acabou de ser publicado"):
        await _short_avulso(ambiente)

    assert ambiente.canal.subidos == 1


@pytest.mark.asyncio
async def test_o_lote_que_chega_enquanto_o_link_e_gravado_nao_repete(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O vídeo subiu, e a gravação do link ainda não terminou: o banco não o mostra."""
    await ambiente.capa("nova.png", NOVA)
    gravando, solta, preparando = asyncio.Event(), asyncio.Event(), asyncio.Event()
    commit = AsyncSession.commit

    async def _commit(sessao: AsyncSession) -> None:
        linhas = [li for li in sessao.dirty if isinstance(li, PublicacaoShort)]
        if any(li.estado == "publicado" for li in linhas) and not gravando.is_set():
            gravando.set()
            await solta.wait()
        await commit(sessao)

    monkeypatch.setattr(AsyncSession, "commit", _commit)
    avulso = asyncio.create_task(_short_avulso(ambiente))
    await asyncio.wait_for(gravando.wait(), 10)

    preparar = publicacao_destinos.preparar_envio

    async def _preparar(*args, **kwargs):
        preparando.set()
        await avulso
        return await preparar(*args, **kwargs)

    monkeypatch.setattr(publicacao_destinos, "preparar_envio", _preparar)
    lote = asyncio.create_task(_short_no_lote(monkeypatch))
    await asyncio.wait_for(preparando.wait(), 10)
    solta.set()
    item = await lote

    assert (item.estado, "acabou de ser publicado" in item.detalhe) == (EstadoItem.PULADO, True)
    assert ambiente.canal.subidos == 1


@pytest.mark.asyncio
async def test_repetir_o_avulso_depois_de_pronto_segue_sendo_gesto_do_operador(
    ambiente: Ambiente,  # noqa: F811
) -> None:
    await ambiente.capa("nova.png", NOVA)

    await _short_avulso(ambiente)
    await _short_avulso(ambiente)

    assert ambiente.canal.subidos == 2


@pytest.mark.asyncio
async def test_o_reels_pela_api_grava_o_link_antes_de_passar_a_vez(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await ambiente.capa("nova.png", NOVA)
    reels = Plataforma.INSTAGRAM_REELS
    destino = instagram_api.DestinoInstagramReelsApi()
    monkeypatch.setitem(publicacao_destinos._REGISTRO, reels, destino)
    monkeypatch.setattr(
        instagram_api, "publicar_reel", lambda *_a: {"video_id": "m1", "url": "https://i/m1"}
    )
    na_vez: list = []
    gravar = publicacao_destinos.registro_do_lote.gravar_no_ar

    async def _gravar(*args):
        na_vez.append(envio_unico.esta_subindo("s1", reels.value))
        await gravar(*args)

    monkeypatch.setattr(publicacao_destinos.registro_do_lote, "gravar_no_ar", _gravar)

    contexto = await publicacao_destinos.montar_contexto("s1")
    await publicacao_destinos.publicar_avulso(reels, contexto)

    assert na_vez == [True, True], "nem a última gravação fica fora da vez"


@pytest.mark.asyncio
async def test_o_corte_publicado_por_outro_caminho_diz_isso(
    ambiente: Ambiente,  # noqa: F811
) -> None:
    async with ambiente.fabrica() as db, db.begin():
        (await db.get(Corte, "c1")).youtube_video_id = "vid1"

    with pytest.raises(EnvioNaoLiberado, match="acabou de ser publicado"):
        await envio_unico.do_corte(ambiente.fabrica, "c1", None, None)


@pytest.mark.asyncio
async def test_nao_se_libera_o_corte_que_esta_subindo(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await ambiente.capa("nova.png", NOVA)
    preso = _Preso(ambiente, monkeypatch)
    envio = asyncio.create_task(_corte_avulso(ambiente))
    await preso.ate_comecar()

    recusa = await liberar_publicacao("c1", "youtube")
    async with ambiente.fabrica() as db:
        marca = (await db.get(Corte, "c1")).youtube_envio_iniciado_em
    preso.solta.set()
    await envio

    assert (recusa["status"], "já está subindo" in recusa["mensagem"]) == ("erro", True)
    assert marca is not None


@pytest.mark.asyncio
@pytest.mark.parametrize("erro", AMBIGUAS, ids=repr)
async def test_sem_a_sessao_de_envio_aberta_a_queda_libera(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    erro: Exception,
) -> None:
    """O pedido que abre a sessão não leva o vídeo: sem ela, nada saiu daqui."""
    await ambiente.capa("nova.png", NOVA)
    _falhar_com(ambiente, monkeypatch, erro, sessao=None)

    await _recusa_do_corte(ambiente)

    assert not await _interrompido_na_tela(ambiente)


@pytest.mark.asyncio
async def test_o_gesto_feito_na_espera_da_raia_nao_vale_para_o_envio_que_parou_depois(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await ambiente.capa("nova.png", NOVA)
    async with ambiente.fabrica() as db, db.begin():
        comum = {"alvo_tipo": "short", "alvo_id": "s1", "plataforma": SHORTS.value}
        db.add(
            PublicacaoShort(id="r1", estado="aguardando", criado_em=datetime(2026, 1, 1), **comum)
        )
        db.add(
            PublicacaoShort(id="r2", estado="publicado", publicado_em=datetime(2026, 1, 2), **comum)
        )

    async def _cai() -> dict:
        raise EnvioIncerto("YouTube", "caiu")

    with pytest.raises(EnvioIncerto):
        await envio_unico.do_item(
            "r1", "short", "s1", SHORTS, ModoPublicacao.API, _cai, envio_unico.pedido()
        )

    assert [p["id"] for p in (await pendencias_de_publicacao.listar())["vivas"]] == ["r1"]
    with pytest.raises(EnvioNaoLiberado):
        await _short_avulso(ambiente)


async def _segundo_short(ambiente: Ambiente) -> None:  # noqa: F811
    (ambiente.projeto / "s2.mp4").write_bytes(b"v")
    async with ambiente.fabrica() as db, db.begin():
        db.add(
            Short(
                id="s2",
                corte_id="c1",
                numero=2,
                titulo_sugerido="Outro trecho",
                inicio_seg=60.0,
                fim_seg=90.0,
                arquivo_short_path="s2.mp4",
            )
        )
        db.add(MetadadoShort(id="ms2", short_id="s2", capa_path="nova.png"))


async def _publicar(short_id: str) -> dict:
    contexto = await publicacao_destinos.montar_contexto(short_id)
    return await publicacao_destinos.publicar_avulso(SHORTS, contexto)


@pytest.mark.asyncio
async def test_republicar_nao_repete_o_que_ainda_subia_quando_o_lote_foi_criado(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Republicar vale para o que já tinha saído; este ninguém pediu para repetir."""
    await ambiente.capa("nova.png", NOVA)
    await _segundo_short(ambiente)
    preso = _Preso(ambiente, monkeypatch)
    avulso = asyncio.create_task(_publicar("s1"))
    await preso.ate_comecar()

    raias: list = []
    monkeypatch.setattr(publicacao_lote, "fire_and_forget", lambda c, name="": raias.append(c))
    lote = await publicacao_lote.criar(
        alvos=[("short", "s2"), ("short", "s1")],
        plataformas=[SHORTS],
        opcoes=publicacao_lote.OpcoesDoLote(republicar=True),
    )
    # O avulso termina enquanto o s1 ainda espera a vez dele na raia.
    preso.solta.set()
    await avulso
    for raia in raias:
        await raia

    s2, s1 = lote.itens
    assert s2.estado is EstadoItem.PUBLICADO
    assert (s1.estado, "acabou de ser publicado" in s1.detalhe) == (EstadoItem.PULADO, True)
    assert ambiente.canal.subidos == 2


@pytest.mark.asyncio
async def test_republicar_repete_o_que_ja_tinha_saido_antes_do_lote(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await ambiente.capa("nova.png", NOVA)
    await _publicar("s1")

    raias: list = []
    monkeypatch.setattr(publicacao_lote, "fire_and_forget", lambda c, name="": raias.append(c))
    lote = await publicacao_lote.criar(
        alvos=[("short", "s1")],
        plataformas=[SHORTS],
        opcoes=publicacao_lote.OpcoesDoLote(republicar=True),
    )
    for raia in raias:
        await raia

    assert lote.itens[0].estado is EstadoItem.PUBLICADO
    assert ambiente.canal.subidos == 2


@pytest.mark.asyncio
async def test_um_video_interrompido_ou_publicado_agora_nao_trava_o_outro(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await ambiente.capa("nova.png", NOVA)
    await _segundo_short(ambiente)
    contexto = await publicacao_destinos.montar_contexto("s2")

    await _fechar_no_meio(_short_avulso, ambiente, monkeypatch)
    await pendencias_de_publicacao.dispensar(
        (await pendencias_de_publicacao.listar())["vivas"][0]["id"]
    )
    await _publicar("s1")
    async with ambiente.fabrica() as db, db.begin():
        db.add(
            PublicacaoShort(
                id="s1-de-novo",
                alvo_tipo="short",
                alvo_id="s1",
                plataforma=SHORTS.value,
                modo="api",
                estado="conferir",
            )
        )

    enviado = await publicacao_destinos.publicar_avulso(SHORTS, contexto)
    assert enviado["video_id"] == "vid1"


@pytest.mark.asyncio
@pytest.mark.parametrize("estado", ["preparando", "conferir"])
async def test_a_fila_mostra_o_interrompido_e_nao_o_item_mais_novo_que_o_encobria(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    estado: str,
) -> None:
    """O mais novo diz "publique de novo"; quem obedecesse subiria o vídeo pela segunda vez."""
    comum = {"alvo_tipo": "short", "alvo_id": "s1", "plataforma": SHORTS.value}
    async with ambiente.fabrica() as db, db.begin():
        db.add(
            PublicacaoShort(
                id="parou", estado=estado, modo="api", criado_em=datetime(2026, 1, 1), **comum
            )
        )
        db.add(
            PublicacaoShort(
                id="nem-saiu", estado="aguardando", criado_em=datetime(2026, 1, 2), **comum
            )
        )
    monkeypatch.setattr(pendencias_de_publicacao, "_agora", lambda: datetime(2026, 1, 3))

    async def _vivas() -> list[str]:
        return [p["id"] for p in (await pendencias_de_publicacao.listar())["vivas"]]

    assert await _vivas() == ["parou"]
    await pendencias_de_publicacao.dispensar("parou")
    assert await _vivas() == ["nem-saiu"]


@pytest.mark.asyncio
async def test_o_interrompido_nao_vence_por_tempo_e_o_do_robo_segue_vencendo(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Fora da fila, ele continuaria impedindo o envio sem o operador ver por quê."""
    async with ambiente.fabrica() as db, db.begin():
        for rede, modo in ((SHORTS, "api"), (Plataforma.TIKTOK, "assistido")):
            db.add(
                PublicacaoShort(
                    id=modo,
                    alvo_tipo="short",
                    alvo_id="s1",
                    plataforma=rede.value,
                    modo=modo,
                    estado="conferir",
                    criado_em=datetime(2026, 1, 1),
                )
            )
    monkeypatch.setattr(pendencias_de_publicacao, "_agora", lambda: datetime(2026, 3, 1))

    fila = await pendencias_de_publicacao.listar()

    assert [p["id"] for p in fila["vivas"]] == ["api"]
    assert [p["id"] for p in fila["fora"]] == ["assistido"]


@pytest.mark.asyncio
@pytest.mark.parametrize("erro", [_recusa(403), TimeoutError("caiu")], ids=["recusa", "queda"])
async def test_o_publiquei_dado_durante_o_envio_sobrevive_a_falha(
    ambiente: Ambiente,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    erro: Exception,
) -> None:
    await ambiente.capa("nova.png", NOVA)

    async def _confirma_e_falha(*_args) -> str:
        await publicacao_lote.confirmar("s1", SHORTS)
        raise EnvioIncerto("YouTube", "caiu") if isinstance(erro, TimeoutError) else erro

    monkeypatch.setattr(DestinoYouTubeShorts, "_enviar", _confirma_e_falha)
    with pytest.raises((EnvioIncerto, HttpError)):
        await _short_avulso(ambiente)

    (linha,) = await _linhas(ambiente)
    assert (linha.estado, linha.publicado_em is not None) == ("publicado", True)
