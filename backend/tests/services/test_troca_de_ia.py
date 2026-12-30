"""RN-90: com a IA da etapa fora, a outra faz o que roda sozinho; o pedido pelo nome é respeitado."""

from __future__ import annotations

import asyncio

import pytest
from app.domain.compartilhado.erros import ConfiguracaoAusente
from app.domain.compartilhado.ia_por_etapa import Etapa
from app.infrastructure import causa_da_falha, disjuntor_ia
from app.infrastructure.claude_cli_erros import ClaudeCliError, LimiteDoClaude
from app.routers import editorial_skills, fila_de_ia
from app.services import metadados_short
from app.services.canal import ia_por_etapa, troca_de_ia
from fastapi import FastAPI
from fastapi.testclient import TestClient

_LIMITE = LimiteDoClaude("You've hit your limit", causa=causa_da_falha.LIMITE_DA_ASSINATURA)


@pytest.fixture(autouse=True)
def canal(tmp_path, monkeypatch):
    db = tmp_path / "settings.db"
    monkeypatch.setattr(ia_por_etapa, "_db_e_canal", lambda *_a: (db, "canal"))
    troca_de_ia.dispensar_avisos()
    yield
    troca_de_ia.dispensar_avisos()


class Gerador:
    """Falha com o erro combinado para cada IA e anota quem foi chamada."""

    def __init__(self, **falhas: BaseException) -> None:
        self.falhas = falhas
        self.chamadas: list[str] = []

    async def __call__(self, ia: str) -> str:
        self.chamadas.append(ia)
        if ia in self.falhas:
            raise self.falhas[ia]
        return f"feito por {ia}"


def _suspender(ia: str, causa: str = causa_da_falha.ERRO_DO_MODELO) -> None:
    for _ in range(3):
        disjuntor_ia.nova_chamada(ia).falhou(ClaudeCliError("caiu", causa=causa))
    assert disjuntor_ia.esta_suspensa(ia)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("erro", "motivo"),
    [
        (_LIMITE, "está no limite"),
        (ClaudeCliError("login", causa=causa_da_falha.SEM_LOGIN), "está sem login"),
        (ClaudeCliError("sem CLI", causa=causa_da_falha.CONFIGURACAO), "não está configurado"),
        (ConfiguracaoAusente("sem chave"), "não está configurado"),
    ],
)
async def test_com_a_ia_fora_a_outra_faz_e_o_aviso_diz_por_que(erro, motivo):
    gerar = Gerador(claude=erro)

    assert await ia_por_etapa.atender(Etapa.CENAS, None, gerar) == ("feito por gemini", "gemini")

    assert gerar.chamadas == ["claude", "gemini"]
    [aviso] = troca_de_ia.avisos()
    assert motivo in aviso and aviso.endswith("o Gemini fez: Cenas.")


@pytest.mark.asyncio
async def test_a_ia_suspensa_nem_e_chamada_e_continua_suspensa():
    _suspender("claude")
    gerar = Gerador()

    assert (await ia_por_etapa.atender(Etapa.CENAS, None, gerar))[1] == "gemini"

    assert gerar.chamadas == ["gemini"]
    assert disjuntor_ia.esta_suspensa("claude"), "trocar não retoma a suspensa"
    assert troca_de_ia.avisos() == ["O Claude está suspenso; o Gemini fez: Cenas."]


@pytest.mark.asyncio
async def test_a_troca_vale_nos_dois_sentidos():
    ia_por_etapa.definir({"cenas": "gemini"})
    sem_login = ClaudeCliError("login", causa=causa_da_falha.SEM_LOGIN)

    _, quem = await ia_por_etapa.atender(Etapa.CENAS, None, Gerador(gemini=sem_login))

    assert quem == "claude"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "erro",
    [
        ValueError("a IA não devolveu cenas"),
        ClaudeCliError("não é JSON", causa=causa_da_falha.RESPOSTA_INVALIDA),
        ClaudeCliError("demorou", causa=causa_da_falha.TIMEOUT),
    ],
)
async def test_erro_que_nao_e_de_ia_fora_nao_troca(erro):
    gerar = Gerador(claude=erro)

    with pytest.raises(type(erro)):
        await ia_por_etapa.atender(Etapa.CENAS, None, gerar)

    assert gerar.chamadas == ["claude"]
    assert troca_de_ia.avisos() == []


@pytest.mark.asyncio
async def test_quem_pediu_pelo_nome_nao_ganha_a_outra():
    gerar = Gerador(claude=_LIMITE)

    with pytest.raises(LimiteDoClaude):
        await ia_por_etapa.atender(Etapa.CENAS, "claude", gerar)

    assert gerar.chamadas == ["claude"]


@pytest.mark.asyncio
async def test_desligada_no_canal_falha_como_antes_e_religa():
    ia_por_etapa.definir_a_troca(False)
    ia_por_etapa.definir({"cenas": "claude"})  # Mexer nas etapas não religa a troca.
    gerar = Gerador(claude=_LIMITE)

    with pytest.raises(LimiteDoClaude):
        await ia_por_etapa.atender(Etapa.CENAS, None, gerar)
    assert gerar.chamadas == ["claude"]

    ia_por_etapa.definir_a_troca(True)
    assert (await ia_por_etapa.atender(Etapa.CENAS, None, gerar))[1] == "gemini"


@pytest.mark.asyncio
async def test_com_as_duas_fora_para_na_segunda_e_diz_os_dois_motivos():
    gerar = Gerador(claude=_LIMITE, gemini=ClaudeCliError("agy caiu"))

    with pytest.raises(troca_de_ia.NenhumaIaAtendeu) as falha:
        await ia_por_etapa.atender(Etapa.CENAS, None, gerar)

    assert gerar.chamadas == ["claude", "gemini"]
    assert "hit your limit" in str(falha.value) and "agy caiu" in str(falha.value)
    assert troca_de_ia.avisos() == []


async def _tres_trocas_que_falham(causa: str) -> None:
    async def gerar(ia: str) -> str:
        if ia == "claude":
            raise _LIMITE
        erro = ClaudeCliError("falhou", causa=causa)
        disjuntor_ia.nova_chamada("gemini").falhou(erro)
        raise erro

    for _ in range(3):
        with pytest.raises(troca_de_ia.NenhumaIaAtendeu):
            await ia_por_etapa.atender(Etapa.CENAS, None, gerar)


@pytest.mark.asyncio
@pytest.mark.parametrize("causa", [causa_da_falha.CONFIGURACAO, causa_da_falha.SEM_LOGIN])
async def test_a_reserva_que_o_operador_nao_usa_nao_vira_aviso_de_suspensa(causa):
    await _tres_trocas_que_falham(causa)
    assert not disjuntor_ia.esta_suspensa("gemini")


@pytest.mark.asyncio
async def test_a_reserva_que_falha_por_outro_motivo_suspende_como_sempre():
    await _tres_trocas_que_falham(causa_da_falha.LIMITE_DA_ASSINATURA)
    assert disjuntor_ia.esta_suspensa("gemini")


@pytest.mark.asyncio
async def test_com_a_outra_ja_suspensa_nao_ha_para_quem_trocar():
    _suspender("gemini")
    gerar = Gerador(claude=_LIMITE)

    with pytest.raises(LimiteDoClaude):
        await ia_por_etapa.atender(Etapa.CENAS, None, gerar)

    assert gerar.chamadas == ["claude"]


@pytest.mark.asyncio
async def test_o_lote_troca_em_vez_de_esperar_e_so_espera_com_as_duas_fora():
    async def gerar(ia: str) -> str:
        await disjuntor_ia.nova_chamada(ia).passar()
        return ia

    _suspender("claude")
    pedido = ia_por_etapa.atender(Etapa.TRECHOS, None, gerar)
    assert await asyncio.wait_for(disjuntor_ia.como_lote(pedido), 1) == ("gemini", "gemini")

    _suspender("gemini")
    esperando = asyncio.create_task(
        disjuntor_ia.como_lote(ia_por_etapa.atender(Etapa.TRECHOS, None, gerar))
    )
    await asyncio.sleep(0.05)
    assert not esperando.done()
    disjuntor_ia.retomar("claude")
    assert await asyncio.wait_for(esperando, 1) == ("claude", "claude")


@pytest.mark.asyncio
async def test_o_lote_espera_a_sua_ia_se_a_outra_tambem_esta_fora():
    """Quem só usa uma IA não perde os cortes do lote porque a outra nunca foi instalada."""
    sem_cli = ClaudeCliError("sem CLI", causa=causa_da_falha.CONFIGURACAO)

    async def gerar(ia: str) -> str:
        if ia == "gemini":
            raise sem_cli
        await disjuntor_ia.nova_chamada(ia).passar()
        return ia

    _suspender("claude")
    esperando = asyncio.create_task(
        disjuntor_ia.como_lote(ia_por_etapa.atender(Etapa.TRECHOS, None, gerar))
    )
    await asyncio.sleep(0.05)
    assert not esperando.done()
    disjuntor_ia.retomar("claude")
    assert await asyncio.wait_for(esperando, 1) == ("claude", "claude")


@pytest.mark.asyncio
async def test_o_post_do_short_troca_sozinho_e_grava_uma_vez(monkeypatch):
    gravados, chamadas = [], []

    async def contexto(_short_id):
        return metadados_short_contexto()

    async def texto(ia, *_a, **_k):
        chamadas.append(ia)
        if ia == "claude":
            raise _LIMITE
        return "TITULO: Um título\nDESCRICAO: Uma descrição"

    async def gravar(short_id, post, **_opcoes):
        gravados.append(short_id)
        return {"ok": True}

    monkeypatch.setattr(metadados_short, "montar_contexto", contexto)
    monkeypatch.setattr(metadados_short, "gerar_texto", texto)
    monkeypatch.setattr(metadados_short, "gravar", gravar)

    assert await metadados_short.gerar_post("s1") == {"ok": True}
    assert (chamadas, gravados) == (["claude", "gemini"], ["s1"])

    with pytest.raises(LimiteDoClaude):
        await metadados_short.gerar_post("s1", "claude")
    assert gravados == ["s1"]


def metadados_short_contexto():
    from types import SimpleNamespace

    campos = "titulo tema_central duracao_seg texto_transcricao gancho_na_tela titulos_recentes"
    vazio = dict.fromkeys(campos.split(), "x")
    return SimpleNamespace(
        **vazio, titulo_visivel=60, titulo_max=100, projeto_id="p1", corte_id="c1"
    )


@pytest.fixture
def http():
    app = FastAPI()
    app.include_router(editorial_skills.router, prefix="/editorial-skills")
    app.include_router(fila_de_ia.router, prefix="/fila-de-ia")
    return TestClient(app)


def test_a_tela_liga_e_desliga_a_troca(http):
    rota = "/editorial-skills/ias-por-etapa"
    assert http.get(rota).json()["troca_sozinha"] is True, "ligada de fábrica"

    http.put(rota, json={"escolhas": {"cenas": "gemini"}})
    assert http.put(rota, json={"troca_sozinha": False}).json()["troca_sozinha"] is False

    lido = http.get(rota).json()
    assert lido["troca_sozinha"] is False
    assert {e["key"]: e["valor"] for e in lido["etapas"]}["cenas"] == "gemini"


def test_o_aviso_junta_as_etapas_e_some_no_entendi(http):
    for etapa in (Etapa.CENAS, Etapa.CENAS, Etapa.METADADOS):
        asyncio.run(_trocar(etapa))

    assert http.get("/fila-de-ia/trocas").json()["avisos"] == [
        "O Claude está no limite; o Gemini fez: Cenas (2), Metadados e capítulos."
    ]
    assert http.delete("/fila-de-ia/trocas").json() == {"avisos": []}


async def _trocar(etapa: Etapa) -> None:
    await ia_por_etapa.atender(etapa, None, Gerador(claude=_LIMITE))
