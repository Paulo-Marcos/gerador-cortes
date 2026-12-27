"""RN-81: o palco dos shorts herda trecho > corte > live > canal > automático.

Pedido → teste:
- a cascata, com o mais próximo vencendo → `test_a_cascata_vence_o_mais_proximo`;
- herança viva, nada copiado → `test_trocar_o_da_live_muda_quem_herda_sem_gravar_no_corte`;
- parcial: o trecho decide um campo e herda o resto → `test_o_trecho_decide_so_o_que_ele_mudou`;
- prévia, render, descrição e contagem leem a mesma cascata
  → `test_previa_render_descricao_e_contagem_concordam`;
- os componentes do preset herdado chegam à tela e ao render sem gravar no corte
  → `test_os_componentes_herdados_chegam_a_tela_e_ao_render` e
  `test_o_render_do_short_fixa_o_palco_herdado`;
- o ajuste do corte sobre o herdado guarda só a diferença
  → `test_ajustar_o_corte_por_cima_do_herdado_guarda_so_a_diferenca`;
- voltar a herdar não deixa o palco antigo preso → `test_voltar_a_herdar_solta_o_palco_antigo`;
- a legenda anda com o palco, o gancho não → `test_a_legenda_vem_com_o_palco_e_o_gancho_nao`;
- sem padrão de live e canal, tudo como antes → `test_sem_padrao_acima_tudo_como_antes`;
- quem escolheu não muda → `test_o_corte_que_escolheu_nao_muda`;
- apagar o preset solta live, canal e corte → `test_apagar_o_preset_solta_todos_os_niveis`;
- junção: o palco que o primeiro herda manda → `test_na_juncao_o_palco_herdado_do_primeiro_manda`;
- pelas rotas, com erro para o que não existe → `TestRotas`.
"""

from __future__ import annotations

import contextvars
import json

import pytest
import pytest_asyncio
from app import database
from app.core import channel_paths
from app.models import Base, Corte, LayoutPreset, Projeto, Short
from app.routers import channels as rota_canais
from app.routers import presets as rota_presets
from app.routers import shorts as rota_shorts
from app.routers.errors import registrar_tratadores
from app.services import corte as servico_do_corte
from app.services import (
    escolha_do_palco,
    palco_componentes,
    palco_padrao,
    palco_por_escopo,
    palco_shorts,
)
from app.services.render import palco_do_short, render_short
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

PESSOA = {"x": 24, "y": 410, "w": 340, "h": 260}
TELA = {"x": 365, "y": 180, "w": 1325, "h": 720}


def _palco(nome: str, contorno: int) -> dict:
    return {"estilo": "limpo", "contorno_short": contorno, "cabecalho": {"nome": nome}}


PRESETS = {
    "corte": {
        "arranjo": "cheia",
        "recortes": {"pessoa": PESSOA},
        "fundo": "linho",
        "legenda_cor": "#111111",
    },
    "live": {
        "arranjo": "dividida_empilhada",
        "recortes": {"pessoa": PESSOA, "tela": TELA},
        "fundo": "topographic",
        "legenda_cor": "#222222",
        "legenda_y": 70.0,
        "palco": _palco("Nome da live", 10),
    },
    "canal": {
        "arranjo": "cheia",
        "recortes": {"pessoa": PESSOA},
        "legenda_cor": "#333333",
        "palco": _palco("Nome do canal", 20),
    },
}


@pytest_asyncio.fixture
async def banco(tmp_path, monkeypatch):
    engine = create_async_engine(f"sqlite+aiosqlite:///{(tmp_path / 'projetos.db').as_posix()}")
    async with engine.begin() as conexao:
        await conexao.run_sync(Base.metadata.create_all)
    fabrica = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    for modulo in (database, palco_shorts, palco_padrao, render_short):
        monkeypatch.setattr(modulo, "AsyncSessionLocal", fabrica)
    ajustes = tmp_path / "settings.db"
    monkeypatch.setattr(channel_paths, "settings_db_path", lambda: ajustes)
    monkeypatch.setattr(channel_paths, "palco_cache_dir", lambda: tmp_path / "_palco_cache")
    palco_componentes.gravar({"estilo": "atual"}, db_path=ajustes, cache_dir=tmp_path)

    async with fabrica() as db:
        db.add_all([Projeto(id="p1", youtube_url="u1"), Projeto(id="p2", youtube_url="u2")])
        for corte_id, projeto_id in (("c1", "p1"), ("c2", "p1"), ("c3", "p2")):
            db.add(
                Corte(
                    id=corte_id,
                    projeto_id=projeto_id,
                    numero=1,
                    inicio_seg=0.0,
                    fim_seg=100.0,
                    inicio_hms="00:00:00.000",
                    fim_hms="00:01:40.000",
                )
            )
            db.add(Short(id=f"s-{corte_id}", corte_id=corte_id, numero=1, inicio_seg=1, fim_seg=30))
        for preset_id, payload in PRESETS.items():
            db.add(
                LayoutPreset(
                    id=preset_id,
                    nome=f"Palco {preset_id}",
                    tipo="palco_short",
                    payload=json.dumps(payload),
                )
            )
        db.add(LayoutPreset(id="g1", nome="Gancho", tipo="gancho_short", payload="{}"))
        await db.commit()
    yield fabrica
    await engine.dispose()


async def _corte(fabrica, corte_id: str = "c1") -> Corte:
    async with fabrica() as db:
        return await db.get(Corte, corte_id)


async def _no_render(fabrica, corte_id: str = "c1") -> tuple[dict, object]:
    """O plano e os componentes que o render do short usa, pelo caminho do `render_short`."""
    async with fabrica() as db:
        corte = await db.get(Corte, corte_id)
        herdado = await palco_padrao.componentes_herdados(db, corte)
    plano = await palco_por_escopo.resolver_palco_do_short(f"s-{corte_id}", corte, herdado)
    return plano, palco_componentes.ler()


@pytest.fixture(autouse=True)
def _contexto_do_render_limpo():
    """O render fixa o palco no contexto; um teste não pode deixá-lo para o próximo."""
    yield
    channel_paths.PALCO_DO_CORTE_NO_RENDER.set("")
    channel_paths.MARCAS_DO_CORTE_NO_RENDER.set("")


@pytest.mark.asyncio
async def test_a_cascata_vence_o_mais_proximo(banco):
    async def vale(corte_id="c1"):
        async with banco() as db:
            cascata = await palco_padrao.ler_cascata(db, await db.get(Corte, corte_id))
        descricao = await palco_shorts.descrever_palco_padrao(corte_id)
        assert descricao["nome"] == cascata.vale.resumo()["nome"]
        return cascata.vale.resumo()

    assert await vale() == {"id": "", "nome": "", "origem": ""}
    await palco_padrao.escolher_do_canal("canal")
    assert await vale() == {"id": "canal", "nome": "Palco canal", "origem": "canal"}
    await palco_padrao.escolher_da_live("p1", "live")
    assert await vale() == {"id": "live", "nome": "Palco live", "origem": "live"}
    assert (await vale("c3"))["origem"] == "canal", "a outra live não muda"
    await palco_shorts.escolher_palco_padrao("c1", "corte")
    assert await vale() == {"id": "corte", "nome": "Palco corte", "origem": "corte"}
    descricao = await palco_shorts.descrever_palco_padrao("c1")
    assert descricao["herda"]["id"] == "live", "o que volta a valer sem a escolha do corte"
    assert (descricao["da_live"], descricao["do_canal"]) == ("live", "canal")

    await palco_shorts.escolher_palco_padrao("c1", "")
    await palco_padrao.escolher_da_live("p1", "")
    assert (await vale())["origem"] == "canal"
    await palco_padrao.escolher_do_canal("")
    assert (await vale())["origem"] == ""


@pytest.mark.asyncio
async def test_trocar_o_da_live_muda_quem_herda_sem_gravar_no_corte(banco):
    await palco_padrao.escolher_da_live("p1", "live")
    assert (await palco_shorts.plano_desenhavel("s-c1"))["arranjo"] == "dividida_empilhada"

    await palco_padrao.escolher_da_live("p1", "canal")
    for corte_id in ("c1", "c2"):
        plano = await palco_shorts.plano_desenhavel(f"s-{corte_id}")
        assert (plano["arranjo"], plano["legenda_cor"]) == ("cheia", "#333333")
        assert (await _corte(banco, corte_id)).palco_padrao == ""
    async with banco() as db:
        short = await db.get(Short, "s-c1")
        assert (short.arranjo_palco, short.palco_preset, short.legenda_cor) == ("", "", "")


@pytest.mark.asyncio
async def test_o_trecho_decide_so_o_que_ele_mudou(banco):
    await palco_padrao.escolher_da_live("p1", "live")
    async with banco() as db:
        (await db.get(Short, "s-c1")).legenda_cor = "#abcdef"
        await db.commit()

    plano = await palco_shorts.plano_desenhavel("s-c1")
    assert plano["legenda_cor"] == "#abcdef"
    assert (plano["arranjo"], plano["fundo_editorial"]) == ("dividida_empilhada", "topographic")


@pytest.mark.asyncio
@pytest.mark.parametrize("nivel", ["live", "canal"])
async def test_previa_render_descricao_e_contagem_concordam(banco, nivel):
    if nivel == "live":
        await palco_padrao.escolher_da_live("p1", "live")
    else:
        await palco_padrao.escolher_do_canal("canal")
    async with banco() as db:
        db.add(
            Short(id="s9", corte_id="c1", numero=2, inicio_seg=1, fim_seg=9, arranjo_palco="cheia")
        )
        await db.commit()

    previa = await palco_shorts.plano_desenhavel("s-c1")
    render, _ = await _no_render(banco)
    descricao = await palco_shorts.descrever_palco_padrao("c1")

    for campo in ("arranjo", "fundo_editorial", "legenda_cor", "legenda_y", "regioes", "origem"):
        assert previa[campo] == render[campo], campo
    assert previa["arranjo"] == PRESETS[nivel]["arranjo"]
    assert (
        previa["origem"]
        == {
            "live": "palco_padrao_da_live",
            "canal": "palco_padrao_do_canal",
        }[nivel]
    )
    assert descricao["herda"]["origem"] == nivel
    assert descricao["nome"] == f"Palco {nivel}"
    assert descricao["customizados"] == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(("nivel", "escopo"), [("live", "projeto"), ("canal", "canal")])
async def test_os_componentes_herdados_chegam_a_tela_e_ao_render(banco, nivel, escopo):
    await palco_padrao.escolher_do_canal("canal")
    if nivel == "live":
        await palco_padrao.escolher_da_live("p1", "live")
    esperado = PRESETS[nivel]["palco"]

    na_tela = await palco_por_escopo.consultar("p1", "c1", "short", com_heranca=True)
    _, no_render = await _no_render(banco)

    assert na_tela["efetivo"] == no_render
    assert na_tela["origem"] == escopo
    assert (no_render.cabecalho.nome, no_render.contorno_short, no_render.estilo) == (
        esperado["cabecalho"]["nome"],
        esperado["contorno_short"],
        "limpo",
    )
    assert escolha_do_palco.ler("corte", "c1", "short") == {}
    assert escolha_do_palco.ler("projeto", "p1", "short") == {}
    horizontal = await palco_por_escopo.consultar("p1", "c1", "horizontal", com_heranca=True)
    assert horizontal["efetivo"].estilo == "atual", "o horizontal tem a cascata dele"


@pytest.mark.asyncio
async def test_o_render_do_short_fixa_o_palco_herdado(banco, monkeypatch, tmp_path):
    async def medir(_):
        return (1920, 1080)

    async def sem_png(*_):
        return None

    monkeypatch.setattr(render_short, "_bruto_em_disco", lambda _: tmp_path / "bruto.mp4")
    monkeypatch.setattr(render_short, "_medir", medir)
    monkeypatch.setattr(palco_do_short.palco_short_png, "obter", sem_png)
    await palco_padrao.escolher_da_live("p1", "live")

    contexto = await render_short._montar_contexto("s-c1")

    assert contexto.origem_palco == "palco_padrao_da_live"
    assert contexto.legenda_cor == "#222222"
    assert palco_componentes.ler().cabecalho.nome == "Nome da live"


@pytest.mark.asyncio
async def test_ajustar_o_corte_por_cima_do_herdado_guarda_so_a_diferenca(banco):
    await palco_padrao.escolher_da_live("p1", "live")
    completo = (await palco_por_escopo.consultar("p1", "c1", "short", com_heranca=True))[
        "efetivo"
    ].para_dict()
    completo["contorno_short"] = 0

    await palco_por_escopo.gravar_com_heranca("corte", "p1", "c1", "short", completo)

    assert escolha_do_palco.ler("corte", "c1", "short") == {"contorno_short": 0}
    assert (await palco_shorts.descrever_palco_padrao("c1"))["ajustes_do_corte"] is True
    # A live troca de palco: o nome acompanha, e só o ajuste do corte fica.
    await palco_padrao.escolher_da_live("p1", "canal")
    _, no_render = await _no_render(banco)
    assert (no_render.cabecalho.nome, no_render.contorno_short) == ("Nome do canal", 0)


@pytest.mark.asyncio
async def test_voltar_a_herdar_solta_o_palco_antigo(banco):
    await palco_padrao.escolher_da_live("p1", "live")
    await palco_shorts.escolher_palco_padrao("c1", "canal")
    # O que a tela faz ao escolher um preset no corte (D-960).
    await palco_por_escopo.gravar_com_heranca(
        "corte", "p1", "c1", "short", PRESETS["canal"]["palco"]
    )
    escolha_do_palco.gravar("corte", "c1", "horizontal", {"estilo": "limpo"})
    assert (await _no_render(banco))[1].cabecalho.nome == "Nome do canal"

    await palco_shorts.escolher_palco_padrao("c1", "")

    plano, no_render = await _no_render(banco)
    assert (plano["arranjo"], no_render.cabecalho.nome) == ("dividida_empilhada", "Nome da live")
    assert (await palco_shorts.descrever_palco_padrao("c1"))["ajustes_do_corte"] is False
    assert escolha_do_palco.ler("corte", "c1", "horizontal") == {"estilo": "limpo"}


@pytest.mark.asyncio
async def test_a_legenda_vem_com_o_palco_e_o_gancho_nao(banco):
    await palco_padrao.escolher_da_live("p1", "live")

    plano = await palco_shorts.plano_desenhavel("s-c1")

    assert (plano["legenda_cor"], plano["legenda_y"]) == ("#222222", 70.0)
    assert (await palco_shorts.descrever_gancho_padrao("c1"))["nome"] == ""


@pytest.mark.asyncio
async def test_sem_padrao_acima_tudo_como_antes(banco):
    async with banco() as db:
        corte = await db.get(Corte, "c1")
        assert await palco_padrao.componentes_herdados(db, corte) is None
    plano, componentes = await _no_render(banco)
    descricao = await palco_shorts.descrever_palco_padrao("c1")

    assert (plano["plano"], plano["origem"]) == (None, palco_shorts.ORIGEM_NENHUMA)
    assert componentes == palco_componentes.ler_do_canal()
    assert (descricao["palco_padrao"], descricao["nome"]) == ("", "")


@pytest.mark.asyncio
async def test_o_corte_que_escolheu_nao_muda(banco):
    await palco_shorts.escolher_palco_padrao("c1", "corte")
    antes = await palco_shorts.plano_desenhavel("s-c1")
    componentes_antes = (await _no_render(banco))[1]

    await palco_padrao.escolher_da_live("p1", "live")
    await palco_padrao.escolher_do_canal("canal")

    assert await palco_shorts.plano_desenhavel("s-c1") == antes
    # O preset do corte é antigo, sem componentes: os da live não podem entrar no lugar.
    assert (await _no_render(banco))[1] == componentes_antes


@pytest.mark.asyncio
async def test_apagar_o_preset_solta_todos_os_niveis(banco):
    await palco_padrao.escolher_do_canal("live")
    await palco_padrao.escolher_da_live("p1", "live")
    await palco_shorts.escolher_palco_padrao("c1", "live")
    escolha_do_palco.gravar("corte", "c1", "short", {"contorno_short": 10})

    async with banco() as db:
        await rota_presets.deletar_preset("live", db)
        await db.commit()

    descricao = await palco_shorts.descrever_palco_padrao("c1")
    assert (descricao["palco_padrao"], descricao["da_live"], descricao["do_canal"]) == ("", "", "")
    assert descricao["ajustes_do_corte"] is False
    async with banco() as db:
        assert (await db.get(Projeto, "p1")).palco_padrao is None


@pytest.mark.asyncio
async def test_na_juncao_o_palco_herdado_do_primeiro_manda(banco, monkeypatch, tmp_path):
    async def sem_transcricao(*_, **__):
        return None

    monkeypatch.setattr(servico_do_corte, "AsyncSessionLocal", banco)
    monkeypatch.setattr(servico_do_corte, "projetos_dir", lambda: tmp_path)
    monkeypatch.setattr(
        servico_do_corte.CorteService, "sincronizar_transcricao_corte", sem_transcricao
    )

    async def juntar(projeto_id: str, sufixo: str) -> Corte:
        async with banco() as db:
            for ordem, palco in enumerate(("", "corte")):
                inicio = ordem * 100.0
                db.add(
                    Corte(
                        id=f"{sufixo}{ordem}",
                        projeto_id=projeto_id,
                        numero=ordem + 1,
                        inicio_seg=inicio,
                        fim_seg=inicio + 100.0,
                        inicio_hms="00:00:00.000",
                        fim_hms="00:01:40.000",
                        palco_padrao=palco,
                    )
                )
            await db.commit()
        await servico_do_corte.CorteService.juntar_cortes(f"{sufixo}0", f"{sufixo}1")
        return await _corte(banco, f"{sufixo}0")

    async with banco() as db:
        db.add_all([Projeto(id="p8", youtube_url="u8"), Projeto(id="p9", youtube_url="u9")])
        await db.commit()
    await palco_padrao.escolher_da_live("p8", "live")

    assert (await juntar("p8", "a")).palco_padrao == ""
    assert (await juntar("p9", "b")).palco_padrao == "corte", "sem herança, como antes"


def test_um_render_nao_deixa_o_palco_herdado_para_o_seguinte(tmp_path, monkeypatch):
    from app.domain.canal.palco_do_escopo import PalcoHerdado

    ajustes = tmp_path / "settings.db"
    monkeypatch.setattr(channel_paths, "settings_db_path", lambda: ajustes)
    herdado = PalcoHerdado("projeto", {"estilo": "limpo"})

    def dois_renders():
        palco_por_escopo.fixar_para_render("p1", "c1", "short", herdado=herdado)
        do_primeiro = palco_componentes.ler().estilo
        palco_por_escopo.fixar_para_render("p2", "c3", "short")
        return do_primeiro, palco_componentes.ler().estilo

    assert contextvars.copy_context().run(dois_renders) == ("limpo", "atual")


class TestRotas:
    @pytest.fixture
    def cliente(self, banco, monkeypatch):
        app = FastAPI()
        registrar_tratadores(app)
        app.include_router(rota_presets.router, prefix="/api/presets")
        app.include_router(rota_shorts.router, prefix="/api/shorts")
        app.include_router(rota_canais.router, prefix="/api/channels")
        monkeypatch.setattr(rota_canais, "_identidade_para_o_palco", lambda _: ("Canal", "@canal"))
        return TestClient(app)

    def test_definir_e_tirar_o_da_live_e_o_do_canal(self, cliente):
        def padrao():
            return cliente.get("/api/shorts/corte/c1/palco-padrao").json()

        do_canal, da_live = (
            "/api/presets/palco/padrao-do-canal",
            "/api/presets/palco/padrao-da-live/p1",
        )
        assert cliente.put(do_canal, json={"preset_id": "canal"}).json() == {"preset_id": "canal"}
        assert cliente.put(da_live, json={"preset_id": "live"}).json() == {"preset_id": "live"}
        assert padrao()["herda"] == {"id": "live", "nome": "Palco live", "origem": "live"}
        cliente.put(da_live, json={"preset_id": ""})
        assert padrao()["herda"]["origem"] == "canal"
        cliente.put(do_canal, json={"preset_id": ""})
        assert padrao()["herda"] == {"id": "", "nome": "", "origem": ""}

    @pytest.mark.parametrize(
        ("url", "preset_id"),
        [
            ("padrao-do-canal", "g1"),
            ("padrao-do-canal", "nao-existe"),
            ("padrao-da-live/p1", "g1"),
            ("padrao-da-live/nao-existe", "live"),
        ],
    )
    def test_o_que_nao_existe_e_recusado(self, cliente, url, preset_id):
        resposta = cliente.put(f"/api/presets/palco/{url}", json={"preset_id": preset_id})
        assert resposta.status_code == 404

    def test_a_tela_do_short_ve_o_cabecalho_do_preset_herdado(self, cliente):
        cliente.put("/api/presets/palco/padrao-da-live/p1", json={"preset_id": "live"})
        url = "/api/channels/x/palco/do-escopo"
        consulta = {"projeto_id": "p1", "corte_id": "c1", "tipo": "short", "com_heranca": True}

        visto = cliente.get(url, params=consulta).json()
        assert (visto["efetivo"]["cabecalho"]["nome"], visto["corte"]) == ("Nome da live", {})
        edicao = {"escopo": "corte", "projeto_id": "p1", "corte_id": "c1", "tipo": "short"}
        gravado = cliente.put(url, json={**edicao, "componentes": {"contorno_short": 0}}).json()
        assert gravado["corte"] == {"contorno_short": 0}
        assert gravado["efetivo"]["cabecalho"]["nome"] == "Nome da live"
