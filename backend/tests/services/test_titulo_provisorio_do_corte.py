"""RN-33: o corte sem título não leva o rótulo à IA, à capa nem ao ar.

A lista de `_o_que_a_ia_le` são os caminhos por onde o título do corte entra num prompt.
"""

import json

import pytest
import pytest_asyncio
from app.domain.compartilhado.erros import PedidoInvalido
from app.models import Base, Corte, MetadadoCorte, Projeto
from app.routers import export as rota_export
from app.routers import metadados as rota_metadados
from app.services import (
    avaliacao_bruto,
    capa_no_chatgpt,
    capa_tiktok,
    cenas_remotion,
    metadados,
    pedidos_capa_chatgpt,
    publicacao_destinos,
    shorts,
    validacao_publicacao,
)
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

ROTULOS = ["Corte manual #3", "[Desvio #4] Trecho manual"]
FALA = [{"start": 0.0, "end": 5.0, "text": "a conta dos juros não fecha"}]


@pytest_asyncio.fixture
async def banco(monkeypatch):
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    for modulo in (
        metadados,
        capa_tiktok,
        avaliacao_bruto,
        shorts,
        pedidos_capa_chatgpt,
        publicacao_destinos,
        validacao_publicacao,
    ):
        monkeypatch.setattr(modulo, "AsyncSessionLocal", factory)
    # O molde do canal pode não citar o título; aqui o que se mede é o que o app põe nele.
    monkeypatch.setattr(
        cenas_remotion.editorial_scaffolds, "resolver_scaffold", lambda _etapa: "TÍTULO: {titulo}"
    )
    yield factory
    await engine.dispose()


async def _gravar(banco, titulo, **metadado):
    async with banco() as db:
        db.add(Projeto(id="p1", youtube_url="https://youtu.be/x"))
        db.add(
            Corte(
                id="c1",
                projeto_id="p1",
                numero=3,
                titulo_proposto=titulo,
                inicio_seg=0.0,
                fim_seg=60.0,
                inicio_hms="00:00:00.000",
                fim_hms="00:01:00.000",
                transcricao_final=json.dumps(FALA),
            )
        )
        if metadado:
            db.add(MetadadoCorte(id="m1", corte_id="c1", **metadado))
        await db.commit()


async def _meta(banco):
    async with banco() as db:
        return await db.get(MetadadoCorte, "m1")


async def _o_que_a_ia_le(banco) -> dict[str, str]:
    servico = metadados.MetadadosService
    async with banco() as db:
        corte = await db.get(Corte, "c1")
    lidos = {
        "metadados": await servico.montar_contexto_meta("c1"),
        "metadados, prompt manual": await servico.montar_prompt_meta("c1"),
        "capa do YouTube, prompt manual": await servico.montar_prompt_thumbnail_externo("c1"),
        "capa do YouTube, agente": await servico.montar_prompt_thumbnail_agente("c1"),
        "capa do TikTok": await capa_tiktok.montar_contexto_da_etiqueta("c1"),
        "cenas": cenas_remotion._texto_da_parte(corte, [], 0, 1),
        "shorts": await shorts.montar_contexto("c1"),
        "avaliação do bruto": await avaliacao_bruto.montar_contexto("c1"),
    }
    try:
        lidos["capa do YouTube"] = await servico.montar_contexto_thumbnail("c1")
    except PedidoInvalido:
        lidos["capa do YouTube"] = ""  # sem título, a IA nem é chamada
    return {nome: str(lido) for nome, lido in lidos.items()}


@pytest.mark.parametrize("rotulo", ROTULOS)
@pytest.mark.asyncio
async def test_o_rotulo_nao_chega_a_nenhuma_ia(banco, rotulo):
    # Ligar o Fire antes de gerar copia o rótulo para o metadado.
    await _gravar(banco, rotulo, titulo_youtube=f"🔥 {rotulo}")

    citam = [nome for nome, lido in (await _o_que_a_ia_le(banco)).items() if rotulo in lido]

    assert citam == []


@pytest.mark.asyncio
async def test_gerado_o_titulo_ele_ocupa_o_lugar_do_rotulo(banco):
    await _gravar(banco, "Corte manual #3", titulo_youtube="A conta dos juros")

    lidos = await _o_que_a_ia_le(banco)

    # Quem escreve o título não recebe o que já escreveu: ancoraria o Regerar nele.
    sem = {nome for nome, lido in lidos.items() if "A conta dos juros" not in lido}
    assert sem == {"metadados", "metadados, prompt manual"}


@pytest.mark.asyncio
async def test_o_titulo_que_o_operador_digitou_segue_indo_a_ia(banco):
    await _gravar(banco, "Hegel de cabeça para baixo")

    sem = [n for n, lido in (await _o_que_a_ia_le(banco)).items() if "Hegel de cabeça" not in lido]

    assert sem == []


@pytest.mark.asyncio
async def test_o_historico_de_titulos_nao_ensina_o_rotulo(banco):
    await _gravar(banco, "x", titulo_youtube="🔥 Corte manual #3")

    assert await metadados.MetadadosService._obter_historico_titulos("outro") == []


@pytest.mark.asyncio
async def test_ia_que_nao_devolve_titulo_nao_grava_o_rotulo(banco):
    await _gravar(banco, "Corte manual #3", titulo_youtube="")

    await metadados.MetadadosService.importar_resultado_meta("c1", {"sinopse": "Um resumo."})

    assert (await _meta(banco)).titulo_youtube == ""


@pytest.mark.parametrize("rotulo", ROTULOS)
@pytest.mark.asyncio
async def test_a_conferencia_do_youtube_recusa_o_rotulo_e_diz_o_que_fazer(banco, rotulo):
    await _gravar(banco, rotulo, titulo_youtube=f"🔥 {rotulo}")

    validacao = await validacao_publicacao.ValidacaoPublicacaoService.validar("c1")

    titulo = next(c for c in validacao["checagens"] if c["id"] == "titulo")
    assert titulo["ok"] is False
    assert "gere os metadados" in titulo["detalhe"]
    assert validacao["bloqueado"] is True


@pytest.mark.parametrize("metadado", [{}, {"titulo_youtube": "🔥 Corte manual #3"}])
@pytest.mark.asyncio
async def test_a_capa_sem_titulo_nem_texto_e_recusada_sem_chamar_a_ia(banco, monkeypatch, metadado):
    async def _ia(*_a, **_k):
        raise AssertionError("não era para chamar a IA")

    monkeypatch.setattr(metadados.capa_do_canal, "gerar_texto_sem_mascote", _ia)
    await _gravar(banco, "Corte manual #3", **metadado)

    with pytest.raises(PedidoInvalido, match="[Gg]ere os metadados"):
        await metadados.MetadadosService.gerar_prompt_thumbnail_via_claude("c1")


@pytest.mark.parametrize("destino", ["youtube", "tiktok"])
@pytest.mark.asyncio
async def test_o_robo_recusa_o_prompt_antigo_com_o_rotulo(banco, monkeypatch, destino):
    monkeypatch.setattr(
        capa_no_chatgpt, "ler_configuracao", lambda: {"projeto_url": "https://chatgpt.com/g/p"}
    )
    await _gravar(banco, "Corte manual #3")

    with pytest.raises(PedidoInvalido, match="Gere o prompt de novo"):
        await pedidos_capa_chatgpt.enfileirar(destino, "c1", 'headline "CORTE MANUAL #3"')


@pytest.mark.parametrize(
    ("titulo", "texto_capa", "provisorio", "impede"),
    [
        ("🔥 Corte manual #3", "", True, True),
        ("🔥 Corte manual #3", "A CONTA NÃO FECHA", True, False),
        ("🔥 A conta dos juros", "", False, False),
    ],
)
@pytest.mark.asyncio
async def test_a_tela_de_metadados_sabe_que_falta_o_titulo(
    banco, titulo, texto_capa, provisorio, impede
):
    await _gravar(banco, "Corte manual #3", titulo_youtube=titulo, texto_capa=texto_capa)

    async with banco() as db:
        lido = await rota_metadados.obter_metadado("c1", db)

    assert lido["titulo_provisorio"] is provisorio
    assert bool(lido["impedimento_da_capa"]) is impede


@pytest.mark.parametrize(
    ("titulo", "pronto"), [("🔥 Corte manual #3", False), ("🔥 A conta dos juros", True)]
)
@pytest.mark.asyncio
async def test_o_painel_de_publicacao_nao_da_por_pronto_o_corte_com_rotulo(
    banco, monkeypatch, titulo, pronto
):
    monkeypatch.setattr(
        rota_export,
        "_artefatos_de_cada_corte",
        lambda cs: {c.id: (True, True, True, "") for c in cs},
    )
    await _gravar(
        banco, "Corte manual #3", titulo_youtube=titulo, descricao_youtube="d", thumbnail_path="t"
    )
    async with banco() as db:
        (await db.get(Corte, "c1")).status = "aprovado"
        await db.commit()
        linha = (await rota_export.status_export("p1", db))["cortes"][0]

    assert linha["pronto_publicar"] is pronto
    assert linha["metadados_completos"] is pronto
    # É por este campo que a tela diz "falta título".
    assert bool(linha["titulo_youtube"]) is pronto


@pytest.mark.parametrize("rotulo", ROTULOS)
@pytest.mark.asyncio
async def test_o_envio_ao_tiktok_recusa_o_rotulo(banco, monkeypatch, tmp_path, rotulo):
    monkeypatch.setattr(publicacao_destinos, "projetos_dir", lambda: tmp_path)
    pasta = tmp_path / "p1" / "cortes" / "c1" / "upload_ready"
    pasta.mkdir(parents=True)
    (pasta / "video.mp4").write_bytes(b"video")
    await _gravar(banco, rotulo, titulo_youtube=f"🔥 {rotulo}")

    with pytest.raises(ValueError, match="gere os metadados"):
        await publicacao_destinos.montar_contexto_do_corte("c1")
