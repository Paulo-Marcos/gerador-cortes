"""RN-91: o render final escreve o texto que falta, e o nome provisório não sai do app.

Bordas falsas: o cliente de IA e o render. O banco é de verdade, em memória.
"""

import asyncio
import json

import pytest
import pytest_asyncio
from app.domain.compartilhado.erros import PedidoInvalido
from app.infrastructure import antigravity_cli_client, claude_cli_client
from app.models import Base, Corte, MetadadoShort, Projeto, Short
from app.services import (
    capa_no_chatgpt,
    capa_short,
    metadados_short,
    pedidos_capa_chatgpt,
    post_do_render,
    publicacao_destinos,
    shorts,
)
from app.services.canal import editorial_scaffolds, editorial_skills
from app.services.publicacao_destinos import Destino
from app.services.render import render_short
from app.services.tasks import esperar_as_tarefas
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

PROVISORIO = "Trecho manual #1"
_POST = {
    "titulo": "O juro que trabalha contra você",
    "descricao": "Por que a dívida cresce.",
    "hashtags": ["juros"],
}


@pytest_asyncio.fixture
async def banco(monkeypatch, tmp_path):
    from app.core import channel_paths

    monkeypatch.setattr(channel_paths, "projetos_dir", lambda: tmp_path)
    (tmp_path / "p1").mkdir()
    (tmp_path / "p1" / "short.mp4").write_bytes(b"video")

    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    for modulo in (metadados_short, capa_short, shorts, publicacao_destinos, pedidos_capa_chatgpt):
        monkeypatch.setattr(modulo, "AsyncSessionLocal", factory)

    async with factory() as db:
        db.add(Projeto(id="p1", youtube_url="u", transcricao_raw="[]"))
        db.add(
            Corte(
                id="c1",
                projeto_id="p1",
                numero=1,
                titulo_proposto="O erro dos juros",
                tema_central="Economia",
                fim_seg=900.0,
                transcricao_final=json.dumps(
                    [{"start": 0.0, "end": 20.0, "texto": "o juro composto trabalha contra"}]
                ),
            )
        )
        db.add(
            Short(
                id="s1",
                corte_id="c1",
                numero=1,
                titulo_sugerido=PROVISORIO,
                fim_seg=30.0,
                arquivo_short_path="short.mp4",
            )
        )
        await db.commit()
    yield factory
    await engine.dispose()


@pytest.fixture(autouse=True)
def skill_e_scaffold(monkeypatch):
    monkeypatch.setattr(
        editorial_skills,
        "resolver_skill",
        lambda key, **kw: editorial_skills.SkillResolvida(
            key=key,
            corpo="expertise",
            modelo="haiku",
            thinking_tokens=0,
            timeout=90.0,
            lentes=[],
            modelo_gemini="gemini-rapido",
        ),
    )
    monkeypatch.setattr(
        editorial_scaffolds,
        "resolver_scaffold",
        lambda key, **kw: editorial_scaffolds._default_scaffold(
            editorial_scaffolds._exigir_catalogo(key)
        ),
    )


class _Ia:
    """A IA falsa: guarda os prompts e só responde quando `liberar` está aceso."""

    def __init__(self):
        self.prompts: list[str] = []
        self.resposta = json.dumps(_POST)
        self.liberar = asyncio.Event()
        self.liberar.set()

    async def __call__(self, prompt, **_):
        self.prompts.append(prompt)
        await self.liberar.wait()
        if isinstance(self.resposta, Exception):
            raise self.resposta
        return self.resposta


@pytest_asyncio.fixture
async def ia(monkeypatch):
    falsa = _Ia()
    monkeypatch.setattr(claude_cli_client, "generate_text", falsa)
    monkeypatch.setattr(antigravity_cli_client, "generate_text", falsa)
    return falsa


@pytest.fixture
def render(monkeypatch):
    """O render dublado: conta quem saiu, sem FFmpeg nem Remotion."""
    prontos: list[tuple[str, bool]] = []

    async def _renderizar(short_id, *, final):
        prontos.append((short_id, final))
        render_short.ShortsProgress.concluir(short_id)

    monkeypatch.setattr(render_short, "_renderizar_em_background", _renderizar)
    return prontos


async def _esperar_o_texto(short_id="s1"):
    await esperar_as_tarefas(f"post-do-short-{short_id[:8]}")


async def _short(banco, short_id="s1") -> Short:
    async with banco() as db:
        return await db.get(Short, short_id)


async def _meta(banco, short_id="s1") -> MetadadoShort | None:
    async with banco() as db:
        return await db.scalar(select(MetadadoShort).where(MetadadoShort.short_id == short_id))


async def _mudar(banco, **campos):
    async with banco() as db:
        short = await db.get(Short, "s1")
        for campo, valor in campos.items():
            setattr(short, campo, valor)
        await db.commit()


# ─── 1. O disparo ───────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_o_render_final_escreve_o_post_e_da_nome_ao_short(banco, ia, render):
    render_short.disparar("s1", final=True)
    await _esperar_o_texto()

    meta = await _meta(banco)
    assert (meta.titulo_youtube, meta.descricao_youtube) == (_POST["titulo"], _POST["descricao"])
    assert (await _short(banco)).titulo_sugerido == _POST["titulo"]
    assert render == [("s1", True)]


@pytest.mark.asyncio
async def test_a_previa_nao_escreve(banco, ia, render):
    render_short.disparar("s1", final=False)
    await asyncio.sleep(0)
    await _esperar_o_texto()

    assert ia.prompts == []


@pytest.mark.asyncio
async def test_o_render_nao_espera_a_ia(banco, ia, render):
    ia.liberar.clear()

    render_short.disparar("s1", final=True)
    while not ia.prompts:
        await asyncio.sleep(0)

    assert render == [("s1", True)]
    assert (await post_do_render.ler("s1"))["escrevendo"] is True
    ia.liberar.set()
    await _esperar_o_texto()
    assert (await post_do_render.ler("s1"))["escrevendo"] is False


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "resposta, na_tela",
    [(RuntimeError("limite da assinatura"), "limite da assinatura"), ("nao e json", "título")],
)
async def test_a_ia_que_falha_nao_derruba_o_video_e_a_tela_sabe(
    banco, ia, render, resposta, na_tela
):
    ia.resposta = resposta

    render_short.disparar("s1", final=True)
    await _esperar_o_texto()

    assert render == [("s1", True)]
    lido = await post_do_render.ler("s1")
    assert lido["gerado"] is False
    assert na_tela in lido["erro"]
    assert lido["sem_titulo"] is True


@pytest.mark.asyncio
async def test_o_post_que_ja_existe_nao_se_reescreve(banco, ia, render):
    async with banco() as db:
        db.add(MetadadoShort(id="m1", short_id="s1", titulo_youtube="escrito à mão"))
        await db.commit()

    render_short.disparar("s1", final=True)
    await _esperar_o_texto()

    assert ia.prompts == []


@pytest.mark.asyncio
async def test_o_que_o_operador_escreveu_enquanto_a_ia_pensava_fica(banco, ia, render):
    ia.liberar.clear()
    render_short.disparar("s1", final=True)
    while not ia.prompts:
        await asyncio.sleep(0)

    await metadados_short.atualizar("s1", titulo="O meu título", hashtags=["selic"])
    ia.liberar.set()
    await _esperar_o_texto()

    meta = await _meta(banco)
    assert meta.titulo_youtube == "O meu título"
    assert json.loads(meta.tags_youtube) == ["selic"]
    # O que faltava, a IA completa.
    assert meta.descricao_youtube == _POST["descricao"]


@pytest.mark.asyncio
async def test_dois_disparos_juntos_geram_uma_vez(banco, ia):
    post_do_render.escrever_se_faltar("s1")
    post_do_render.escrever_se_faltar("s1")
    await _esperar_o_texto()

    assert len(ia.prompts) == 1


@pytest.mark.asyncio
async def test_o_botao_nao_gera_por_cima_do_que_esta_em_voo(banco, ia):
    ia.liberar.clear()
    post_do_render.escrever_se_faltar("s1")

    with pytest.raises(PedidoInvalido, match="já está escrevendo"):
        await post_do_render.escrever_a_pedido("s1", "claude")

    ia.liberar.set()
    await _esperar_o_texto()
    assert len(ia.prompts) == 1


@pytest.mark.asyncio
async def test_tentar_de_novo_depois_da_falha(banco, ia):
    ia.resposta = RuntimeError("caiu")
    post_do_render.escrever_se_faltar("s1")
    await _esperar_o_texto()

    ia.resposta = json.dumps(_POST)
    await post_do_render.escrever_a_pedido("s1", "claude")

    lido = await post_do_render.ler("s1")
    assert (lido["gerado"], lido["erro"], lido["sem_titulo"]) == (True, "", False)


# ─── 2. O nome ──────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_o_titulo_que_o_operador_digitou_no_short_fica(banco, ia):
    await _mudar(banco, titulo_sugerido="A minha frase")

    await metadados_short.gerar_post("s1")

    assert (await _short(banco)).titulo_sugerido == "A minha frase"


@pytest.mark.asyncio
async def test_o_titulo_escrito_a_mao_no_post_tambem_da_nome(banco):
    await metadados_short.atualizar("s1", titulo="Escrevi eu mesmo")

    assert (await _short(banco)).titulo_sugerido == "Escrevi eu mesmo"


@pytest.mark.asyncio
async def test_a_ia_que_devolve_o_rotulo_nao_grava(banco, ia):
    ia.resposta = json.dumps({"titulo": PROVISORIO, "descricao": "d"})

    assert (await metadados_short.gerar_post("s1"))["gerado"] is False
    assert (await _short(banco)).titulo_sugerido == PROVISORIO


# ─── 3. A IA nunca lê o rótulo ──────────────────────────────────────────────


@pytest.mark.asyncio
async def test_o_pedido_do_post_nao_cita_o_rotulo(banco, ia):
    async with banco() as db:
        db.add(Short(id="s2", corte_id="c1", numero=2))
        db.add(MetadadoShort(id="m2", short_id="s2", titulo_youtube="Trecho manual #2"))
        await db.commit()

    await metadados_short.gerar_post("s1")

    (prompt,) = ia.prompts
    assert "trecho manual" not in prompt.lower()
    assert "O erro dos juros" in prompt


@pytest.mark.asyncio
async def test_nem_o_do_corte_criado_de_um_trecho_removido(banco, ia):
    async with banco() as db:
        (await db.get(Corte, "c1")).titulo_proposto = "[Desvio #2] Trecho manual"
        await db.commit()

    await metadados_short.gerar_post("s1")

    assert "trecho manual" not in ia.prompts[0].lower()


@pytest.mark.asyncio
async def test_o_pedido_do_gancho_nao_cita_o_rotulo(banco):
    contexto = await shorts.montar_contexto_do_gancho("s1")

    assert contexto.titulo == "O erro dos juros"


# ─── 4. A capa ──────────────────────────────────────────────────────────────

_PROMPT_DA_CAPA = (
    "Bold editorial illustration, vertical 9:16 1080x1920, subject centered inside the middle "
    'square, headline "JUROS" in bright yellow with a thick black outline, high contrast.'
)


@pytest.mark.asyncio
async def test_a_capa_sem_titulo_nem_gancho_e_recusada_sem_chamar_a_ia(banco, ia):
    with pytest.raises(PedidoInvalido, match="título"):
        await capa_short.gerar_prompt("s1")

    assert ia.prompts == []
    assert "título" in (await capa_short.ler_prompt("s1"))["impedimento"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "campos", [{"gancho_tela": "o juro trabalha contra você"}, {"titulo_sugerido": "A dívida"}]
)
async def test_com_gancho_ou_titulo_a_capa_segue(banco, ia, campos):
    await _mudar(banco, **campos)
    ia.resposta = _PROMPT_DA_CAPA

    assert await capa_short.gerar_prompt("s1") == _PROMPT_DA_CAPA
    assert "trecho manual" not in ia.prompts[0].lower()
    assert (await capa_short.ler_prompt("s1")) == {"prompt": _PROMPT_DA_CAPA, "impedimento": ""}


@pytest.mark.asyncio
async def test_o_robo_recusa_a_capa_sem_titulo_e_o_prompt_antigo_com_o_rotulo(banco, monkeypatch):
    monkeypatch.setattr(capa_no_chatgpt, "ler_configuracao", lambda: {"projeto_url": "https://x"})

    with pytest.raises(PedidoInvalido, match="título"):
        await pedidos_capa_chatgpt.enfileirar("short", "s1", _PROMPT_DA_CAPA)

    await _mudar(banco, titulo_sugerido="A dívida")
    with pytest.raises(PedidoInvalido, match="de novo"):
        await pedidos_capa_chatgpt.enfileirar("short", "s1", 'headline "TRECHO MANUAL #1"')


@pytest.mark.asyncio
async def test_o_prompt_guardado_com_o_rotulo_nao_volta_a_tela(banco):
    async with banco() as db:
        db.add(
            MetadadoShort(id="m1", short_id="s1", prompt_capa='headline "TRECHO MANUAL #1" yellow')
        )
        await db.commit()

    assert (await capa_short.ler_prompt("s1"))["prompt"] == ""


@pytest.mark.asyncio
async def test_subir_a_arte_pronta_continua_livre(banco):
    assert (await capa_short.subir_arte("s1", b"img", "arte.png"))["tem_capa"] is True


# ─── 5. A publicação ────────────────────────────────────────────────────────


class _DestinoFalso(Destino):
    plataforma = publicacao_destinos.Plataforma.INSTAGRAM_REELS


@pytest.mark.asyncio
async def test_short_sem_titulo_nao_vai_ao_ar_e_a_previa_avisa(banco):
    contexto = await publicacao_destinos.montar_contexto("s1")

    assert contexto.base.titulo == ""
    with pytest.raises(ValueError, match="título"):
        await publicacao_destinos.preparar_envio(_DestinoFalso(), contexto)
    pacote = await _DestinoFalso().preparar(contexto)
    assert any("título" in aviso for aviso in pacote.avisos)


@pytest.mark.asyncio
async def test_short_sem_nome_num_corte_provisorio_avisa_o_mesmo_que_a_publicacao(banco):
    """Sem nome próprio, o short herda o do corte: a tela e a publicação leem o mesmo nome."""
    async with banco() as db:
        (await db.get(Short, "s1")).titulo_sugerido = ""
        (await db.get(Corte, "c1")).titulo_proposto = PROVISORIO
        await db.commit()

    contexto = await publicacao_destinos.montar_contexto("s1")

    assert contexto.sem_titulo is True
    assert (await post_do_render.ler("s1"))["sem_titulo"] is True


@pytest.mark.asyncio
async def test_com_o_post_escrito_publica_com_ele(banco, ia):
    await metadados_short.gerar_post("s1")

    contexto = await publicacao_destinos.montar_contexto("s1")
    pacote = await publicacao_destinos.preparar_envio(_DestinoFalso(), contexto)

    assert pacote.metadados.titulo.startswith(_POST["titulo"])
