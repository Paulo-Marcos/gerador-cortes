"""Os capítulos da descrição seguem o trecho da live, e sobem no tempo do vídeo final (RN-74).

Banco e serviços são os de verdade; só o FFmpeg, a IA e a API do YouTube são trocados. O
corte vai de 1000 s a 1100 s da live: "Assunto B" começa em 1030 s e "Assunto C" em 1080 s.
"""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from app.domain.corte.metadado_corte import formatar_bloco_capitulos
from app.models import Corte, MetadadoCorte
from app.routers import export as export_router
from app.routers import metadados as rotas
from app.services import arranjo, capitulos_do_corte, metadados, validacao_publicacao, youtube
from app.services.metadados import MetadadosService
from app.services.regioes_do_bruto import prender_e_reler
from app.services.render import origem_dos_artefatos
from sqlalchemy import select

from tests.services.test_layout_segue_o_trecho import bancada  # noqa: F401 — fixture

_CORPO = "Corpo com  dois espaços. Debate às 20:00."
_DA_IA = {
    "sinopse": _CORPO,
    "hashtags": ["x"],
    "chapters": [
        {"inicio": "00:00", "titulo": "Assunto A"},
        {"inicio": "00:30", "titulo": "Assunto B"},
        {"inicio": "01:20", "titulo": "Assunto C"},
    ],
}


@pytest.fixture
def corte(bancada, monkeypatch):  # noqa: F811
    for modulo in (metadados, validacao_publicacao, youtube):
        monkeypatch.setattr(modulo, "AsyncSessionLocal", bancada.sessoes)
    for modulo in (validacao_publicacao, youtube, origem_dos_artefatos, export_router):
        monkeypatch.setattr(modulo, "projetos_dir", lambda: bancada.projetos)
    monkeypatch.setattr(metadados, "registrar_skill_usada", MagicMock())
    monkeypatch.setattr(metadados, "bloco_variacao_de", lambda _lentes: "")
    monkeypatch.setattr(
        metadados.editorial_skills, "resolver_skill", lambda _c: SimpleNamespace(lentes=[])
    )
    monkeypatch.setattr(
        metadados.editorial_scaffolds, "resolver_scaffold", lambda _c: "{resumo_historico}"
    )
    return bancada


async def _gerar_metadados(monkeypatch, enquanto_a_ia_pensa=None):
    async def ia(*_a, **_k):
        if enquanto_a_ia_pensa:
            await enquanto_a_ia_pensa()
        return dict(_DA_IA)

    monkeypatch.setattr(metadados, "gerar_json", ia)
    await MetadadosService.gerar_metadados_via_claude("c1")


async def _descricao(bancada) -> str:  # noqa: F811
    async with bancada.sessoes() as db:
        consulta = select(MetadadoCorte).where(MetadadoCorte.corte_id == "c1")
        return (await db.scalars(consulta)).one().descricao_youtube


async def _editar(bancada, troca) -> None:  # noqa: F811
    async with bancada.sessoes() as db:
        consulta = select(MetadadoCorte).where(MetadadoCorte.corte_id == "c1")
        meta = (await db.scalars(consulta)).one()
        meta.descricao_youtube = troca(meta.descricao_youtube)
        await db.commit()


def _linhas(descricao: str) -> list[str]:
    return [linha for linha in descricao.splitlines() if linha[:2].isdigit() and linha[2] == ":"]


@pytest.mark.asyncio
async def test_remover_um_trecho_leva_os_capitulos_junto(corte, monkeypatch):
    await corte.gerar_bruto()
    await _gerar_metadados(monkeypatch)
    antes = await _descricao(corte)

    await corte.remover_trecho((1005, 1025))
    await corte.gerar_bruto()

    depois = await _descricao(corte)
    assert _linhas(depois) == ["00:00 Assunto A", "00:10 Assunto B", "01:00 Assunto C"]
    assert depois == antes.replace("00:30", "00:10").replace("01:20", "01:00")


@pytest.mark.asyncio
async def test_o_capitulo_do_trecho_que_saiu_some_e_volta_com_ele(corte, monkeypatch):
    await corte.gerar_bruto()
    await _gerar_metadados(monkeypatch)
    antes = await _descricao(corte)

    await corte.remover_trecho((1030, 1080))
    await corte.gerar_bruto()
    assert _linhas(await _descricao(corte)) == ["00:00 Assunto A", "00:30 Assunto C"]

    await corte.remover_trecho()
    await corte.gerar_bruto()
    assert await _descricao(corte) == antes


@pytest.mark.asyncio
async def test_o_silencio_tirado_enquanto_a_ia_pensa_entra_na_conta(corte, monkeypatch):
    """A primeira geração pede bruto e metadados juntos: a IA lê a fala ainda com silêncios."""

    async def o_bruto_sai():
        await corte.remover_trecho((1005, 1015))
        await corte.gerar_bruto()

    await _gerar_metadados(monkeypatch, o_bruto_sai)
    linhas = _linhas(await _descricao(corte))
    assert linhas == ["00:00 Assunto A", "00:20 Assunto B", "01:10 Assunto C"]


@pytest.mark.asyncio
async def test_a_ia_responde_antes_de_o_primeiro_bruto_sair(corte, monkeypatch):
    await _gerar_metadados(monkeypatch)
    await corte.remover_trecho((1005, 1015))
    await corte.gerar_bruto()
    linhas = _linhas(await _descricao(corte))
    assert linhas == ["00:00 Assunto A", "00:20 Assunto B", "01:10 Assunto C"]


@pytest.mark.asyncio
async def test_mover_um_bloco_reordena_os_capitulos(corte, monkeypatch):
    await corte.gerar_bruto()
    await _gerar_metadados(monkeypatch)
    await arranjo.dividir("c1", 1080.0)
    await arranjo.mover("c1", 1, 0)
    await corte.gerar_bruto()
    linhas = _linhas(await _descricao(corte))
    assert linhas == ["00:00 Assunto C", "00:20 Assunto A", "00:50 Assunto B"]


@pytest.mark.asyncio
async def test_a_linha_que_o_operador_mudou_segue_o_lugar_novo(corte, monkeypatch):
    await corte.gerar_bruto()
    await _gerar_metadados(monkeypatch)
    await _editar(corte, lambda d: d.replace("00:30 Assunto B", "00:40 Do operador") + "\nP.S.")

    await corte.remover_trecho((1005, 1025))
    await corte.gerar_bruto()

    depois = await _descricao(corte)
    assert _linhas(depois) == ["00:00 Assunto A", "00:20 Do operador", "01:00 Assunto C"]
    assert depois.startswith(_CORPO) and depois.endswith("\nP.S.")


@pytest.mark.asyncio
async def test_metadado_antigo_nao_e_convertido_por_palpite(corte):
    texto = "Corpo\n\n00:00 A\n00:30 B\n01:20 C"
    async with corte.sessoes() as db:
        db.add(MetadadoCorte(id="m1", corte_id="c1", descricao_youtube=texto))
        await db.commit()
    await corte.gerar_bruto()
    await corte.remover_trecho((1005, 1025))
    await corte.gerar_bruto()
    assert await _descricao(corte) == texto


def _final_feito_de(bancada, trechos) -> None:  # noqa: F811
    final = bancada.projetos / "p1" / "cortes" / "c1" / "upload_ready" / "video.mp4"
    final.parent.mkdir(parents=True, exist_ok=True)
    final.write_bytes(b"x" * 99)
    registro = {"identidade": "x", "bruto": "b", "trechos": trechos}
    (final.parent / "video.mp4.origem.json").write_text(json.dumps(registro))


async def _o_que_sobe(monkeypatch) -> str:
    monkeypatch.setattr(validacao_publicacao, "probe_duracao", AsyncMock(return_value=100.0))
    livre = AsyncMock(return_value={"bloqueado": False})
    monkeypatch.setattr(youtube.trava_de_capa, "conferir_no_youtube", livre)
    monkeypatch.setattr(
        youtube.YouTubeService, "_get_credentials", staticmethod(lambda: (object(), None))
    )
    api = MagicMock()
    monkeypatch.setattr(youtube, "build", lambda *_a, **_k: api)
    monkeypatch.setattr(youtube, "MediaFileUpload", MagicMock())
    monkeypatch.setattr(youtube.youtube_api, "proxima_parte", lambda _r: (None, {"id": "VID"}))
    subir = AsyncMock(side_effect=lambda _s, _c, _e, envio: envio())
    monkeypatch.setattr(youtube.envio_unico, "do_corte", subir)
    monkeypatch.setattr(youtube.YouTubeService, "_por_na_playlist", MagicMock())
    monkeypatch.setattr(youtube.passos, "liberar_arquivos", AsyncMock(return_value=None))
    monkeypatch.setattr(youtube.studio_youtube, "agendar", MagicMock())
    resposta = await youtube.YouTubeService.upload_video("c1")
    assert resposta["status"] == "ok", resposta
    return api.videos().insert.call_args.kwargs["body"]["snippet"]["description"]


@pytest.mark.asyncio
async def test_sobe_no_tempo_do_video_final_e_nao_no_do_bruto_mais_novo(corte, monkeypatch):
    await corte.gerar_bruto()
    await _gerar_metadados(monkeypatch)
    _final_feito_de(corte, [(1000.0, 1100.0)])
    await corte.remover_trecho((1005, 1025))
    await corte.gerar_bruto()
    assert "00:10 Assunto B" in await _descricao(corte)

    linhas = _linhas(await _o_que_sobe(monkeypatch))
    assert linhas == ["00:00 Assunto A", "00:30 Assunto B", "01:20 Assunto C"]


def test_zero_sem_o_digito_da_frente_vale():
    capitulos = [{"inicio": i, "titulo": "T"} for i in ("0:00", "1:00", "2:00")]
    assert formatar_bloco_capitulos(capitulos) == "Capítulos:\n00:00 T\n01:00 T\n02:00 T"


# ── A tela e a conferência ──────────────────────────────────────────────────


async def _avisos_na_tela(bancada) -> list[str]:  # noqa: F811
    async with bancada.sessoes() as db:
        (corte,) = (await db.scalars(select(Corte))).all()[:1]
        corte.status = "processado"
        await db.commit()
        (item,) = (await export_router.status_export("p1", db))["cortes"]
    return item["avisos_do_envio"]


async def _checagem(chave: str) -> dict:
    relatorio = await validacao_publicacao.ValidacaoPublicacaoService.validar("c1")
    return next(c for c in relatorio["checagens"] if c["id"] == chave)


@pytest.mark.asyncio
async def test_a_tela_que_nao_viu_a_troca_nao_traz_o_tempo_antigo_de_volta(corte, monkeypatch):
    await corte.gerar_bruto()
    await _gerar_metadados(monkeypatch)
    na_tela = await _descricao(corte)
    await corte.remover_trecho((1005, 1025))
    await corte.gerar_bruto()

    pedido = rotas.AtualizarMetadadoRequest(descricao_youtube=na_tela + "\nP.S.")
    async with corte.sessoes() as db:
        await rotas.atualizar_metadado("c1", pedido, db)

    depois = await _descricao(corte)
    assert _linhas(depois) == ["00:00 Assunto A", "00:10 Assunto B", "01:00 Assunto C"]
    assert depois.endswith("\nP.S.")


@pytest.mark.asyncio
async def test_a_tela_recebe_o_que_o_youtube_recusaria(corte, monkeypatch):
    await corte.gerar_bruto()
    await _gerar_metadados(monkeypatch)
    async with corte.sessoes() as db:
        assert (await rotas.obter_metadado("c1", db))["avisos_dos_capitulos"] == []
    await _editar(corte, lambda d: d.replace("01:20 Assunto C", "00:35 Assunto C"))
    async with corte.sessoes() as db:
        (aviso,) = (await rotas.obter_metadado("c1", db))["avisos_dos_capitulos"]
    assert "Assunto B" in aviso and "10 segundos" in aviso


@pytest.mark.asyncio
async def test_sem_registro_do_video_so_pede_para_conferir(corte, monkeypatch):
    monkeypatch.setattr(validacao_publicacao, "probe_duracao", AsyncMock(return_value=100.0))
    await corte.gerar_bruto()
    await _gerar_metadados(monkeypatch)
    _final_feito_de(corte, [])
    checagem = await _checagem("capitulos")
    assert not checagem["ok"] and not checagem["bloqueante"]
    assert "confira" in checagem["detalhe"]
    (na_janela_de_publicar,) = await _avisos_na_tela(corte)
    assert "confira" in na_janela_de_publicar
    assert await _o_que_sobe(monkeypatch) == await _descricao(corte)

    _final_feito_de(corte, [(1000.0, 1100.0)])
    assert (await _checagem("capitulos"))["ok"]
    assert await _avisos_na_tela(corte) == []


@pytest.mark.asyncio
async def test_descricao_longa_demais_avisa_o_que_nao_sobe(corte, monkeypatch):
    monkeypatch.setattr(validacao_publicacao, "probe_duracao", AsyncMock(return_value=100.0))
    await _gerar_metadados(monkeypatch)
    assert (await _checagem("descricao_tamanho"))["ok"]
    await _editar(corte, lambda _d: "é" * 2500 + "x" * 7)
    checagem = await _checagem("descricao_tamanho")
    assert not checagem["ok"] and not checagem["bloqueante"] and "em 7 " in checagem["detalhe"]


@pytest.mark.asyncio
async def test_lista_que_o_operador_desordenou_nao_e_mexida(corte, monkeypatch):
    await corte.gerar_bruto()
    await _gerar_metadados(monkeypatch)
    await _editar(corte, lambda d: d.replace("01:20 Assunto C", "00:20 Assunto C"))
    antes = await _descricao(corte)
    await corte.remover_trecho((1005, 1025))
    await corte.gerar_bruto()
    assert await _descricao(corte) == antes


@pytest.mark.asyncio
async def test_a_descricao_do_operador_fica_quando_a_ia_so_completa(corte, monkeypatch):
    texto = "Minha descrição\n\n00:00 X\n00:30 Y\n01:20 Z"
    async with corte.sessoes() as db:
        db.add(MetadadoCorte(id="m1", corte_id="c1", descricao_youtube=texto))
        await db.commit()
    await corte.gerar_bruto()
    await _gerar_metadados(monkeypatch)
    await corte.remover_trecho((1005, 1025))
    await corte.gerar_bruto()
    assert await _descricao(corte) == texto


async def _salvar(bancada, texto: str) -> None:  # noqa: F811
    async with bancada.sessoes() as db:
        await rotas.atualizar_metadado(
            "c1", rotas.AtualizarMetadadoRequest(descricao_youtube=texto), db
        )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("de", "para"),
    [("00:30 A", "00:40 A"), ("Assunto B", "Outro nome"), ("00:30 Assunto B\n", "")],
    ids=["tempo", "título", "linha apagada"],
)
@pytest.mark.parametrize("bruto_igual", [False, True])
async def test_o_operador_pode_voltar_atras(corte, monkeypatch, de, para, bruto_igual):
    await corte.gerar_bruto()
    await _gerar_metadados(monkeypatch)
    if bruto_igual:
        await corte.gerar_bruto()
    original = await _descricao(corte)
    assert de in original
    await _salvar(corte, original.replace(de, para))
    assert await _descricao(corte) == original.replace(de, para)
    await _salvar(corte, original)
    assert await _descricao(corte) == original


@pytest.mark.asyncio
async def test_nenhum_capitulo_no_video_novo_pede_para_conferir(corte, monkeypatch):
    await corte.gerar_bruto()
    await _gerar_metadados(monkeypatch)
    antes = await _descricao(corte)
    _final_feito_de(corte, [(1200.0, 1300.0)])
    assert any("confira" in aviso for aviso in await _avisos_na_tela(corte))

    async with corte.sessoes() as db:
        meta = (await db.scalars(select(MetadadoCorte))).one()
        monkeypatch.setattr(capitulos_do_corte, "trechos_de_agora", lambda _c: [(1200.0, 1300.0)])
        await capitulos_do_corte.levar_os_capitulos(db, await db.get(Corte, "c1"))
        assert (meta.descricao_youtube, meta.capitulos_na_live) == (antes, "")


@pytest.mark.asyncio
async def test_salvar_no_meio_da_troca_do_bruto_espera_por_ela(corte, monkeypatch):
    """A troca já escreveu e ainda não terminou quando o operador salva o corpo do texto."""
    await corte.gerar_bruto()
    await _gerar_metadados(monkeypatch)
    na_tela = await _descricao(corte)
    async with corte.sessoes() as troca:
        do_bruto = await troca.get(Corte, "c1")
        await prender_e_reler(troca, do_bruto)
        with monkeypatch.context() as m:
            novos = [(1000.0, 1005.0), (1025.0, 1100.0)]
            m.setattr(capitulos_do_corte, "trechos_de_agora", lambda _c: novos)
            await capitulos_do_corte.levar_os_capitulos(troca, do_bruto)
        await troca.flush()
        salvar = asyncio.create_task(_salvar(corte, na_tela + "\nP.S."))
        await asyncio.sleep(0.2)
        assert not salvar.done(), "gravaria por cima da troca"
        await troca.commit()
    await salvar
    depois = await _descricao(corte)
    assert _linhas(depois) == ["00:00 Assunto A", "00:10 Assunto B", "01:00 Assunto C"]
    assert depois.endswith("\nP.S.")
