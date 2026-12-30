"""RN-33: o corte sem título não leva o rótulo à IA, à capa nem ao ar.

A lista de `_o_que_a_ia_le` são os caminhos por onde o título do corte entra num prompt.
"""

import json

import pytest
import pytest_asyncio
from app.domain.compartilhado.erros import PedidoInvalido
from app.models import Base, Corte, MetadadoCorte, MetadadoShort, Projeto, Short
from app.routers import export as rota_export
from app.routers import metadados as rota_metadados
from app.services import (
    avaliacao_bruto,
    capa_no_chatgpt,
    capa_short,
    capa_tiktok,
    cenas_remotion,
    metadados,
    pedidos_capa_chatgpt,
    publicacao_destinos,
    shorts,
    thumbnail,
    validacao_publicacao,
)
from app.services.corte import CorteService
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
        thumbnail,
        pedidos_capa_chatgpt,
        publicacao_destinos,
        validacao_publicacao,
    ):
        monkeypatch.setattr(modulo, "AsyncSessionLocal", factory)
    # O molde do canal pode não citar o título nem o resumo; aqui o que se mede é o que o app põe nele.
    monkeypatch.setattr(
        cenas_remotion.editorial_scaffolds,
        "resolver_scaffold",
        lambda _etapa: "TÍTULO: {titulo} RESUMO: {resumo}",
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


async def _criar_do_desvio(banco, motivo, **metadado) -> str:
    """O corte nasce pela função do app: ela copia o motivo para o título E para o resumo."""
    async with banco() as db:
        db.add(Projeto(id="p1", youtube_url="https://youtu.be/x"))
        desvio = {"inicio_hms": "00:00:10", "fim_hms": "00:00:40", "motivo": motivo}
        db.add(
            Corte(
                id="c0",
                projeto_id="p1",
                numero=3,
                titulo_proposto="O corte de origem",
                inicio_seg=0.0,
                fim_seg=60.0,
                inicio_hms="00:00:00",
                fim_hms="00:01:00",
                desvios=json.dumps([desvio]),
            )
        )
        await db.commit()
        corte = await CorteService.criar_corte_do_desvio(db, "c0", 0)
        corte.transcricao_final = json.dumps(FALA)
        if metadado:
            db.add(MetadadoCorte(id="m1", corte_id=corte.id, **metadado))
        await db.commit()
        return corte.id


def _com_video_pronto(monkeypatch, tmp_path, corte_id):
    monkeypatch.setattr(publicacao_destinos, "projetos_dir", lambda: tmp_path)
    pasta = tmp_path / "p1" / "cortes" / corte_id / "upload_ready"
    pasta.mkdir(parents=True)
    (pasta / "video.mp4").write_bytes(b"video")


async def _meta(banco):
    async with banco() as db:
        return await db.get(MetadadoCorte, "m1")


async def _o_que_a_ia_le(banco, corte_id="c1") -> dict[str, str]:
    servico = metadados.MetadadosService
    async with banco() as db:
        corte = await db.get(Corte, corte_id)
    lidos = {
        "metadados": await servico.montar_contexto_meta(corte_id),
        "metadados, prompt manual": await servico.montar_prompt_meta(corte_id),
        "capa do YouTube, prompt manual": await servico.montar_prompt_thumbnail_externo(corte_id),
        "capa do YouTube, agente": await servico.montar_prompt_thumbnail_agente(corte_id),
        "capa do TikTok": await capa_tiktok.montar_contexto_da_etiqueta(corte_id),
        "cenas": cenas_remotion._texto_da_parte(corte, [], 0, 1),
        "shorts": await shorts.montar_contexto(corte_id),
        "avaliação do bruto": await avaliacao_bruto.montar_contexto(corte_id),
    }
    try:
        lidos["capa do YouTube"] = await servico.montar_contexto_thumbnail(corte_id)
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


@pytest.mark.parametrize("titulo_gerado", ["", "🔥 [Desvio #3] Trecho manual", "A conta dos juros"])
@pytest.mark.asyncio
async def test_o_corte_do_trecho_removido_nao_leva_o_rotulo_nem_pelo_resumo(banco, titulo_gerado):
    corte_id = await _criar_do_desvio(banco, "Trecho manual", titulo_youtube=titulo_gerado)

    lidos = await _o_que_a_ia_le(banco, corte_id)

    citam = [nome for nome, lido in lidos.items() if "trecho manual" in lido.lower()]
    assert citam == []


@pytest.mark.asyncio
async def test_o_motivo_escrito_pelo_operador_segue_no_resumo(banco):
    corte_id = await _criar_do_desvio(banco, "A tangente sobre juros")

    lidos = await _o_que_a_ia_le(banco, corte_id)

    assert "desvio do Corte #3: A tangente sobre juros" in lidos["metadados"]


@pytest.mark.asyncio
async def test_a_legenda_do_tiktok_nao_leva_o_rotulo(banco, monkeypatch, tmp_path):
    corte_id = await _criar_do_desvio(banco, "Trecho manual", titulo_youtube="A conta dos juros")
    _com_video_pronto(monkeypatch, tmp_path, corte_id)

    base = (await publicacao_destinos.montar_contexto_do_corte(corte_id)).base

    assert (base.titulo, base.descricao) == ("A conta dos juros", "")


@pytest.mark.asyncio
async def test_a_etiqueta_do_tiktok_nao_le_o_prompt_antigo_com_o_rotulo(banco):
    antigo = 'headline "TRECHO MANUAL" in yellow'
    await _gravar(banco, "x", titulo_youtube="A conta dos juros", prompt_thumbnail=antigo)

    assert (await capa_tiktok.montar_contexto_da_etiqueta("c1")).prompt_thumbnail == ""
    with pytest.raises(capa_tiktok.CapaTikTokError, match="Gere antes o prompt"):
        await capa_tiktok.gerar_prompt_da_arte("c1")


@pytest.mark.asyncio
async def test_a_imagem_pelo_gemini_recusa_o_prompt_antigo_com_o_rotulo(banco, monkeypatch):
    postas = []
    monkeypatch.setattr(
        rota_metadados, "fire_and_forget", lambda tarefa, **_k: (tarefa.close(), postas.append(1))
    )
    await _gravar(banco, "Corte manual #3", prompt_thumbnail='headline "CORTE MANUAL #3"')
    async with banco() as db:
        with pytest.raises(PedidoInvalido, match="Gere o prompt de novo"):
            await rota_metadados.gerar_thumbnail("c1", db)
        assert postas == []

        (await db.get(MetadadoCorte, "m1")).prompt_thumbnail = 'headline "A CONTA NÃO FECHA"'
        await db.commit()
        await rota_metadados.gerar_thumbnail("c1", db)
    assert postas == [1]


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


@pytest.mark.parametrize("no_texto_da_capa", [False, True])
@pytest.mark.asyncio
async def test_o_robo_aceita_a_manchete_que_vem_do_titulo_de_verdade(
    banco, monkeypatch, no_texto_da_capa
):
    monkeypatch.setattr(
        capa_no_chatgpt, "ler_configuracao", lambda: {"projeto_url": "https://chatgpt.com/g/p"}
    )
    monkeypatch.setattr(
        pedidos_capa_chatgpt, "fire_and_forget", lambda tarefa, **_k: tarefa.close()
    )
    if no_texto_da_capa:
        await _gravar(banco, "Corte manual #3", texto_capa="TRECHO MANUAL DO CARRO")
    else:
        await _gravar(banco, "[Desvio #4] Trecho manual do carro")

    pedido = await pedidos_capa_chatgpt.enfileirar(
        "youtube", "c1", 'headline "TRECHO MANUAL DO CARRO"'
    )
    pedidos_capa_chatgpt._pedidos.pop(("youtube", "c1"))

    assert pedido.corte_id == "c1"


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
    _com_video_pronto(monkeypatch, tmp_path, "c1")
    await _gravar(banco, rotulo, titulo_youtube=f"🔥 {rotulo}")

    with pytest.raises(ValueError, match="gere os metadados"):
        await publicacao_destinos.montar_contexto_do_corte("c1")


@pytest.mark.asyncio
async def test_no_short_a_manchete_do_titulo_de_verdade_tambem_vale(banco, monkeypatch):
    monkeypatch.setattr(capa_short, "AsyncSessionLocal", banco)
    await _gravar(banco, "x")
    prompt = 'headline "TRECHO MANUAL DO CARRO"'
    async with banco() as db:
        db.add(Short(id="s1", corte_id="c1", numero=1, titulo_sugerido="Trecho manual do carro"))
        db.add(MetadadoShort(id="ms1", short_id="s1", prompt_capa=prompt))
        await db.commit()

    assert (await capa_short.ler_prompt("s1"))["prompt"] == prompt
    assert await pedidos_capa_chatgpt._leva_o_rotulo("short", "s1", prompt) is False
    assert await pedidos_capa_chatgpt._leva_o_rotulo("short", "s1", '"TRECHO MANUAL #3"') is True
