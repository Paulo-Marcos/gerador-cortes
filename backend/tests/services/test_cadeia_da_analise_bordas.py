"""RN-61, as bordas: o que a cadeia NÃO faz sozinha, e como ela para e volta."""

import json
from datetime import datetime

import pytest
import pytest_asyncio
from app import database
from app.core.channel_paths import projetos_dir, resolver_do_projeto
from app.infrastructure import causa_da_falha, disjuntor_ia
from app.models import Corte, Projeto, StatusCorte, StatusProjeto
from app.services import cadeia_da_analise, corte, encerramento, retomada_da_cadeia, tasks
from app.services.canal import ia_por_etapa
from app.services.registro_da_cadeia import pedir_a_cadeia
from sqlalchemy import event, update

from tests.services.cadeia_de_mentira import (
    Banco,
    IasDeMentira,
    cliente,
    criar_live,
    esperar,
    esperar_o_fundo,
    falas,
    ligar_o_youtube,
    subir_o_backend,
)

_URL = "https://www.youtube.com/watch?v=pVpYFXQS5Gk"


@pytest.fixture
def ias(monkeypatch) -> IasDeMentira:
    de_mentira = IasDeMentira()
    de_mentira.ligar(monkeypatch)
    ligar_o_youtube(monkeypatch)
    yield de_mentira
    de_mentira.soltar.set()


@pytest_asyncio.fixture
async def banco(tmp_path, monkeypatch):
    aberto = Banco(tmp_path / "projetos.db", monkeypatch)
    await aberto.abrir()
    yield aberto
    await aberto.fechar()


def _live(projeto_id: str, status: StatusProjeto, **campos) -> Projeto:
    dados = {"transcricao_raw": json.dumps(falas()), "duracao_segundos": 900, **campos}
    return Projeto(id=projeto_id, youtube_url=_URL, status=status, **dados)


async def _situacao(http, projeto_id: str) -> dict:
    corpo = (await http.get(f"/api/projetos/{projeto_id}/cadeia")).json()
    return {**corpo, "etapas": {e["etapa"]: e for e in corpo["etapas"]}}


def _video_no_disco(projeto_id: str) -> None:
    video = resolver_do_projeto("video.mkv", projeto_id)
    video.parent.mkdir(parents=True, exist_ok=True)
    video.write_bytes(b"mkv")


async def _riscar(projeto_id: str, titulo: str) -> None:
    async with database.AsyncSessionLocal() as db, db.begin():
        await db.execute(
            update(Corte)
            .where(Corte.projeto_id == projeto_id, Corte.titulo_proposto == titulo)
            .values(status=StatusCorte.REJEITADO)
        )


# ─── atualizar o app não analisa o que já estava lá ───────────────────────────


@pytest.mark.asyncio
async def test_live_antiga_em_pronto_nao_e_analisada_ao_subir(banco, ias):
    await banco.gravar(_live("antiga", StatusProjeto.PRONTO))

    assert await subir_o_backend() == []
    await esperar_o_fundo()

    assert ias.chamadas == []
    assert (await banco.projeto("antiga")).status == StatusProjeto.PRONTO
    async with cliente() as http:
        situacao = await _situacao(http, "antiga")
    assert (situacao["etapas"], situacao["pode_repetir"]) == ({}, False)


@pytest.mark.asyncio
async def test_refazer_a_transcricao_de_uma_live_antiga_nao_pede_analise(banco, ias):
    _video_no_disco("antiga")
    await banco.gravar(_live("antiga", StatusProjeto.PRONTO, arquivo_video_path="video.mkv"))
    async with cliente() as http:
        resposta = await http.post("/api/projetos/antiga/refazer-transcricao")
        assert resposta.status_code == 200, resposta.text
        await esperar_o_fundo()
    assert ias.chamadas == []


# ─── o reinício não deixa live presa ──────────────────────────────────────────


@pytest.mark.asyncio
async def test_live_presa_em_analisando_sem_cadeia_e_destravada(banco, ias):
    await banco.gravar(
        _live("ja-tinha-cortes", StatusProjeto.ANALISANDO, ultima_analise_em=datetime(2026, 12, 1)),
        _live("primeira-analise", StatusProjeto.ANALISANDO),
    )

    assert await subir_o_backend() == []

    assert (await banco.projeto("ja-tinha-cortes")).status == StatusProjeto.ANALISADO
    primeira = await banco.projeto("primeira-analise")
    assert primeira.status == StatusProjeto.ERRO
    assert "interrompida pelo reinício" in primeira.erro_msg
    assert ias.chamadas == []


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [StatusProjeto.PENDENTE, StatusProjeto.BAIXANDO])
async def test_download_cortado_pelo_reinicio_diz_o_que_faltou_e_o_reiniciar_leva_ao_fim(
    banco, ias, status
):
    await banco.gravar(
        _live("baixando", status, transcricao_raw="", cadeia_da_analise=pedir_a_cadeia())
    )

    await subir_o_backend()

    projeto = await banco.projeto("baixando")
    assert projeto.status == StatusProjeto.ERRO
    assert "download foi interrompido" in projeto.erro_msg

    async with cliente() as http:
        assert (await http.post("/api/projetos/baixando/reiniciar")).status_code == 200
        await esperar_o_fundo()
    assert (await banco.projeto("baixando")).status == StatusProjeto.ANALISADO
    assert all(c["desvios"] for c in (await banco.cortes("baixando")).values())


@pytest.mark.asyncio
async def test_reinicio_no_meio_dos_trechos_so_faz_os_que_faltam(banco, ias):
    ias.segurar = ("claude", "CORTE-B")
    async with cliente() as http:
        projeto_id = await criar_live(http)
        await esperar(lambda: ias.chamadas[-1:] == [("claude", "CORTE-B")])
        situacao = await _situacao(http, projeto_id)
        assert situacao["etapas"]["trechos"]["situacao"] == "rodando"
        assert (situacao["trechos_feitos"], situacao["trechos_total"]) == (1, 3)

        ias.soltar.set()
        await encerramento.encerrar_com_calma()
        ias.segurar = None
        ias.chamadas.clear()
        assert await subir_o_backend() == [projeto_id]
        await esperar_o_fundo()

    assert ias.chamadas == [("claude", "CORTE-B"), ("gemini", "CORTE-C")]
    assert [c["geracoes"] for c in (await banco.cortes(projeto_id)).values()] == [1, 1, 1]


@pytest.mark.asyncio
async def test_corte_riscado_antes_da_vez_dele_nao_ganha_trechos(banco, ias):
    ias.segurar = ("claude", "CORTE-B")
    async with cliente() as http:
        projeto_id = await criar_live(http)
        await esperar(lambda: ias.chamadas[-1:] == [("claude", "CORTE-B")])
        await _riscar(projeto_id, "CORTE-C")
        ias.soltar.set()
        await esperar_o_fundo()
    assert ("gemini", "CORTE-C") not in ias.chamadas
    assert [c["geracoes"] for c in (await banco.cortes(projeto_id)).values()] == [1, 1, 0]


@pytest.mark.asyncio
async def test_live_antiga_em_erro_sem_legenda_reiniciada_vai_ate_os_trechos(
    banco, ias, monkeypatch
):
    """Transcrita no computador em segundo plano: quem termina é ela, não o clique."""
    ligar_o_youtube(monkeypatch, com_legenda=False)
    await banco.gravar(
        _live(
            "sem-legenda", StatusProjeto.ERRO, transcricao_raw="[]", arquivo_video_path="video.mkv"
        )
    )
    _video_no_disco("sem-legenda")

    async with cliente() as http:
        resposta = await http.post("/api/projetos/sem-legenda/reiniciar")
        assert resposta.json()["etapa"] == "transcrever"
        await esperar_o_fundo()

    assert (await banco.projeto("sem-legenda")).status == StatusProjeto.ANALISADO
    cortes = await banco.cortes("sem-legenda")
    assert len(cortes) == 3
    assert all(c["desvios"] for c in cortes.values())


# ─── o botão manual convive com a cadeia ──────────────────────────────────────


@pytest.mark.asyncio
async def test_o_clique_no_meio_da_cadeia_e_recusado_e_nada_roda_em_dobro(banco, ias):
    ias.segurar = ("claude", "analise")
    async with cliente() as http:
        projeto_id = await criar_live(http)
        await esperar(lambda: ias.analises() == ["claude"])

        intervalo = {"inicio_hms": "00:00:10", "fim_hms": "00:10:00"}
        for rota in (
            f"/api/projetos/{projeto_id}/analisar-intervalo",
            f"/api/projetos/{projeto_id}/cadeia",
            f"/api/projetos/{projeto_id}/cadeia/repetir",
            f"/api/projetos/{projeto_id}/reanalisar",
            f"/api/claude/projeto/{projeto_id}/analisar?provider=gemini",
        ):
            resposta = await http.post(rota, json=intervalo)
            assert resposta.status_code == 400, f"{rota}: {resposta.text}"
            assert "já está em andamento" in resposta.json()["detail"]

        ias.soltar.set()
        await esperar_o_fundo()
    assert ias.analises() == ["claude", "gemini"]


@pytest.mark.asyncio
async def test_pedir_de_novo_soma_sem_apagar_nem_regerar_trechos(banco, ias):
    async with cliente() as http:
        projeto_id = await criar_live(http)
        await esperar_o_fundo()
        await _riscar(projeto_id, "CORTE-B")
        antes = await banco.cortes(projeto_id)
        ias.chamadas.clear()

        resposta = await http.post(f"/api/projetos/{projeto_id}/cadeia")
        assert resposta.status_code == 202, resposta.text
        await esperar_o_fundo()

    assert ias.chamadas == [("claude", "analise"), ("gemini", "analise")]
    assert await banco.cortes(projeto_id) == antes


@pytest.mark.asyncio
async def test_pedir_numa_live_antiga_analisa_com_as_duas(banco, ias):
    await banco.gravar(_live("antiga", StatusProjeto.PRONTO))
    async with cliente() as http:
        assert (await http.post("/api/projetos/antiga/cadeia")).status_code == 202
        await esperar_o_fundo()
    assert ias.analises() == ["claude", "gemini"]
    assert all(c["desvios"] for c in (await banco.cortes("antiga")).values())


@pytest.mark.asyncio
async def test_sem_transcricao_ou_sem_nada_a_repetir_a_recusa_diz_o_motivo(banco, ias):
    await banco.gravar(_live("vazia", StatusProjeto.ERRO, transcricao_raw="[]"))
    async with cliente() as http:
        pedir = await http.post("/api/projetos/vazia/cadeia")
        repetir = await http.post("/api/projetos/vazia/cadeia/repetir")
        sumida = await http.post("/api/projetos/nao-existe/cadeia")
    assert (pedir.status_code, repetir.status_code, sumida.status_code) == (400, 400, 404)
    assert "transcrição" in pedir.json()["detail"]
    # A recusa não deixa a live marcada como em curso.
    assert cadeia_da_analise.andamento("vazia") is None


# ─── parar e voltar ───────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_cancelar_pela_fila_para_de_vez_e_o_repetir_retoma(banco, ias):
    ias.segurar = ("gemini", "analise")
    async with cliente() as http:
        projeto_id = await criar_live(http)
        await esperar(lambda: ias.chamadas[-1:] == [("gemini", "analise")])

        tarefa = {"job_id": f"task:cadeia-da-analise-{projeto_id[:8]}"}
        cancelada = await http.post("/api/export/fila-global/cancelar", json=tarefa)
        assert cancelada.status_code == 200, cancelada.text
        ias.soltar.set()
        await esperar_o_fundo()

        assert (await banco.projeto(projeto_id)).status == StatusProjeto.ANALISADO
        situacao = await _situacao(http, projeto_id)
        assert situacao["etapas"]["claude"]["situacao"] == "feita"
        assert "Interrompida" in situacao["etapas"]["gemini"]["motivo"]
        assert situacao["pode_repetir"] is True
        # Quem mandou parar não quer que o próximo boot recomece.
        assert await subir_o_backend() == []

        ias.segurar = None
        ias.chamadas.clear()
        assert (await http.post(f"/api/projetos/{projeto_id}/cadeia/repetir")).status_code == 202
        await esperar_o_fundo()
    assert ias.analises() == ["gemini"]
    assert all(c["desvios"] for c in (await banco.cortes(projeto_id)).values())


@pytest.mark.asyncio
async def test_ia_suspensa_nos_trechos_espera_o_retomar(banco, ias, monkeypatch):
    """RN-52: o lote dos trechos espera; a live seguinte não fica presa atrás dele."""
    # Com a troca ligada, a outra IA faria o corte (RN-90, `test_troca_de_ia.py`).
    sem_troca = ia_por_etapa.IasPorEtapa(ia_por_etapa.PADRAO, troca_sozinha=False)
    monkeypatch.setattr(ia_por_etapa, "ler", lambda: sem_troca)
    ias.segurar = ("claude", "CORTE-A")
    async with cliente() as http:
        projeto_id = await criar_live(http)
        await esperar(lambda: ias.chamadas[-1:] == [("claude", "CORTE-A")])
        ias.soltar.set()
        disjuntor = disjuntor_ia._disjuntores.obter()["gemini"]
        for _ in range(10):
            chamada = disjuntor_ia.nova_chamada("gemini", etapa="teste")
            disjuntor.contar_falha(
                chamada, causa_da_falha.ErroDoCli("limite", causa=causa_da_falha.SEM_LOGIN)
            )
        await esperar(lambda: cadeia_da_analise.andamento(projeto_id).trechos_feitos == 2)
        assert ("gemini", "CORTE-C") not in ias.chamadas
        assert not cadeia_da_analise._vez.obter().locked()

        disjuntor_ia.retomar("gemini")
        await esperar_o_fundo()
    assert ias.chamadas[-1] == ("gemini", "CORTE-C")
    assert not tasks._background_tasks


@pytest.mark.asyncio
async def test_corte_que_falha_nos_trechos_aparece_e_repetir_faz_so_ele(banco, ias, monkeypatch):
    de_verdade = corte.CorteService.gerar_trechos_via_claude
    falhar = {"ligado": True}

    async def gerar(corte_id, provider="claude"):
        async with database.AsyncSessionLocal() as db:
            titulo = (await db.get(Corte, corte_id)).titulo_proposto
        if falhar["ligado"] and titulo == "CORTE-B":
            raise ValueError("resposta truncada")
        return await de_verdade(corte_id, provider)

    monkeypatch.setattr(corte.CorteService, "gerar_trechos_via_claude", staticmethod(gerar))
    async with cliente() as http:
        projeto_id = await criar_live(http)
        await esperar_o_fundo()

        motivo = (await _situacao(http, projeto_id))["etapas"]["trechos"]["motivo"]
        assert "1 corte ficou sem trechos" in motivo
        assert "resposta truncada" in motivo

        falhar["ligado"] = False
        ias.chamadas.clear()
        assert (await http.post(f"/api/projetos/{projeto_id}/cadeia/repetir")).status_code == 202
        await esperar_o_fundo()
    assert ias.chamadas == [("claude", "CORTE-B")]


@pytest.mark.asyncio
@pytest.mark.parametrize("rota", ["cadeia", "cadeia/repetir"])
async def test_id_que_nao_e_de_uma_live_e_recusado_antes_do_disco(banco, ias, rota):
    """As rotas da cadeia chegam ao download da legenda, que cria pasta com o id da live."""
    antes = set(projetos_dir().glob("*"))

    async with cliente() as http:
        resposta = await http.post(f"/api/projetos/..%5Cfora/{rota}")

    await esperar_o_fundo()
    assert resposta.status_code in (400, 404)
    assert set(projetos_dir().glob("*")) == antes
    assert cadeia_da_analise.andamento("..\\fora") is None


# ─── a IA que respondeu fora da cadeia também dá baixa nela ───────────────────


async def _live_sem_o(ias, http, *quebradas: str) -> str:
    ias.quebradas = dict.fromkeys(quebradas, "Sessão vencida")
    projeto_id = await criar_live(http)
    await esperar_o_fundo()
    ias.quebradas = {}
    ias.chamadas.clear()
    return projeto_id


@pytest.mark.asyncio
async def test_a_ia_que_faltava_respondendo_pelo_botao_encerra_a_pendencia(banco, ias):
    async with cliente() as http:
        projeto_id = await _live_sem_o(ias, http, "gemini")
        assert (await _situacao(http, projeto_id))["pode_repetir"] is True

        botao = await http.post(f"/api/claude/projeto/{projeto_id}/analisar?provider=gemini")
        assert botao.status_code == 200, botao.text
        await esperar_o_fundo()

        situacao = await _situacao(http, projeto_id)
        assert situacao["etapas"]["gemini"] == {
            "etapa": "gemini",
            "situacao": "feita",
            "motivo": "",
        }
        assert situacao["pode_repetir"] is False
        ias.chamadas.clear()
        assert (await http.post(f"/api/projetos/{projeto_id}/cadeia/repetir")).status_code == 400
        assert await subir_o_backend() == []
    assert ias.chamadas == []


@pytest.mark.asyncio
async def test_com_as_duas_falhando_o_botao_resolve_so_a_que_respondeu(banco, ias):
    async with cliente() as http:
        projeto_id = await _live_sem_o(ias, http, "claude", "gemini")
        botao = await http.post(f"/api/claude/projeto/{projeto_id}/analisar?provider=claude")
        assert botao.status_code == 200, botao.text
        await esperar_o_fundo()
        etapas = (await _situacao(http, projeto_id))["etapas"]
        assert (etapas["claude"]["situacao"], etapas["gemini"]["situacao"]) == ("feita", "falhou")

        ias.chamadas.clear()
        assert (await http.post(f"/api/projetos/{projeto_id}/cadeia/repetir")).status_code == 202
        await esperar_o_fundo()
    assert ias.analises() == ["gemini"]


@pytest.mark.asyncio
async def test_reanalisar_do_zero_da_baixa_no_claude(banco, ias):
    async with cliente() as http:
        projeto_id = await _live_sem_o(ias, http, "claude")
        assert (await http.post(f"/api/projetos/{projeto_id}/reanalisar")).status_code == 200
        await esperar_o_fundo()
        situacao = await _situacao(http, projeto_id)
    assert situacao["etapas"]["claude"]["situacao"] == "feita"
    assert situacao["pode_repetir"] is False


@pytest.mark.asyncio
async def test_botao_que_falha_nao_da_baixa(banco, ias):
    async with cliente() as http:
        projeto_id = await _live_sem_o(ias, http, "gemini")
        ias.quebradas = {"gemini": "Sessão vencida"}
        await http.post(f"/api/claude/projeto/{projeto_id}/analisar?provider=gemini")
        await esperar_o_fundo()
        assert (await _situacao(http, projeto_id))["etapas"]["gemini"]["situacao"] == "falhou"


# ─── a transcrição de horas não é lida à toa ──────────────────────────────────


@pytest.mark.asyncio
async def test_a_tela_e_o_boot_nao_carregam_a_transcricao(banco, ias):
    """A tela pergunta a cada 3 s, e o boot passa por toda live que já teve a cadeia."""
    lidas: list[str] = []
    await banco.gravar(_live("feita", StatusProjeto.ANALISADO, cadeia_da_analise=pedir_a_cadeia()))
    motor = database.AsyncSessionLocal.kw["bind"].sync_engine

    def anotar(_c, _cursor, sql, *_resto):
        lidas.append(sql)

    event.listen(motor, "before_cursor_execute", anotar)
    await cadeia_da_analise.situacao("feita")
    monitoradas = len(lidas)
    async with database.AsyncSessionLocal() as db:
        await db.execute(retomada_da_cadeia._interrompidas())
    event.remove(motor, "before_cursor_execute", anotar)

    assert 0 < monitoradas < len(lidas)
    colunas = [sql.split("FROM")[0] for sql in lidas]
    assert not [c for c in colunas if "projetos.transcricao_raw" in c and "substr" not in c], (
        colunas
    )


# ─── a Biblioteca não chama para analisar a live que já vai ser analisada ─────


async def _na_biblioteca(http, projeto_id: str) -> tuple[str, bool]:
    lista = (await http.get("/api/projetos")).json()
    da_lista = next(p for p in lista if p["id"] == projeto_id)
    da_live = (await http.get(f"/api/projetos/{projeto_id}")).json()
    assert da_live["analise_pedida"] == da_lista["analise_pedida"]
    return da_lista["status"], da_lista["analise_pedida"]


@pytest.mark.asyncio
async def test_a_live_que_espera_a_vez_diz_que_a_analise_vem(banco, ias):
    await banco.gravar(_live("antiga", StatusProjeto.PRONTO))
    ias.segurar = ("claude", "analise")
    async with cliente() as http:
        primeira = await criar_live(http, "bbbbbbbbbbb")
        await esperar(lambda: ias.analises() == ["claude"])
        segunda = await criar_live(http, "aaaaaaaaaaa")
        await esperar(
            lambda: (
                (a := cadeia_da_analise.andamento(segunda)) is not None
                and a.etapa == cadeia_da_analise.AGUARDANDO
            )
        )

        assert await _na_biblioteca(http, primeira) == ("analisando", True)
        assert await _na_biblioteca(http, segunda) == ("pronto", True)
        assert await _na_biblioteca(http, "antiga") == ("pronto", False)

        ias.soltar.set()
        await esperar_o_fundo()
        assert await _na_biblioteca(http, segunda) == ("analisado", False)
