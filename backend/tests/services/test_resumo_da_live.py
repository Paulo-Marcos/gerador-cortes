"""RN-93: "Montar resumo" lê a live, grava o roteiro na montagem e não mexe no que existe."""

from __future__ import annotations

import json
import re
import threading

import pytest
import pytest_asyncio
from app import database
from app.config import settings
from app.core import channel_paths
from app.core.channel_paths import projetos_dir
from app.infrastructure import causa_da_falha
from app.models import AssuntoDaLive, Corte, Montagem, PassagemGuardada, StatusProjeto, Tema
from app.services import pedido_do_resumo, resumo_da_live, tasks
from sqlalchemy import func, select

from tests.services.assuntos_de_mentira import live_pronta
from tests.services.cadeia_de_mentira import (
    ESPERA_SEG,
    Banco,
    IasDeMentira,
    cliente,
    esperar,
    esperar_o_fundo,
)

_LIVE = "live-1"
_ROTA = f"/api/projetos/{_LIVE}/resumo-da-live"
_ALVO = {"duracao_min": 2, "duracao_max": 3}


def _item(de, ate, pergunta, papel):
    return {"da_fala": de, "ate_fala": ate, "pergunta": pergunta, "papel": papel}


# Cada fala dura 5 s: três passagens de 50 s, fora da ordem da live.
ROTEIRO = [
    _item(100, 109, "O que mudou?", "abertura"),
    _item(0, 9, "Como começou?", "contexto"),
    _item(50, 59, "E quem discorda?", "conclusao"),
]


def _frases(quantas=180) -> list[dict]:
    return [
        {"start": i * 5.0, "end": i * 5.0 + 5, "texto": f"Esta é a frase {i}."}
        for i in range(quantas)
    ]


class IasDoResumo(IasDeMentira):
    def __init__(self) -> None:
        super().__init__()
        self.pedidos: list[tuple[str, str]] = []
        # Uma por pedido; a última vale para os seguintes.
        self.respostas: list[list[dict]] = [ROTEIRO]
        self.preso = False
        self.soltar_o_resumo = threading.Event()

    def responder(self, ia: str, prompt: str) -> dict:
        self.pedidos.append((ia, prompt))
        if self.preso:
            self.soltar_o_resumo.wait(ESPERA_SEG)
        if ia in self.quebradas:
            raise causa_da_falha.ErroDoCli(self.quebradas[ia], causa=causa_da_falha.SEM_LOGIN)
        passagens = self.respostas[min(len(self.pedidos), len(self.respostas)) - 1]
        if callable(passagens):
            passagens = passagens(prompt)
        ultima = re.search(r'"ultima_fala": (\d+)', prompt)
        return {"passagens": passagens, "ultima_fala": int(ultima[1])}


@pytest.fixture
def ias(monkeypatch):
    de_mentira = IasDoResumo()
    de_mentira.ligar(monkeypatch)
    pedido_do_resumo._falhas.clear()
    yield de_mentira
    de_mentira.soltar_o_resumo.set()


@pytest_asyncio.fixture
async def banco(tmp_path, monkeypatch):
    monkeypatch.setattr(channel_paths, "settings_db_path", lambda: tmp_path / "settings.db")
    aberto = Banco(tmp_path / "projetos.db", monkeypatch)
    await aberto.abrir()
    yield aberto
    await aberto.fechar()


async def _semear(banco, *outras, video=True, **campos) -> None:
    dados = {"transcricao_raw": json.dumps(_frases()), "data_live": "2026-01-02", **campos}
    await banco.gravar(live_pronta(_LIVE, **dados), *outras)
    arquivo = projetos_dir() / _LIVE / "video.mkv"
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.unlink(missing_ok=True)
    if video:
        arquivo.write_bytes(b"mkv")


def _corte(numero, inicio, fim, status="aprovado", **campos) -> Corte:
    dados = {"titulo_proposto": f"Corte {numero}", "inicio_seg": inicio, "fim_seg": fim, **campos}
    return Corte(id=f"c{numero}", projeto_id=_LIVE, numero=numero, status=status, **dados)


def _tirar(inicio, fim, **campos) -> str:
    return json.dumps([{"inicio_seg": inicio, "fim_seg": fim, **campos}])


async def _ler(http) -> dict:
    resposta = await http.get(_ROTA)
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


async def _pedir(http, status=202, **corpo) -> str:
    resposta = await http.post(_ROTA, json={**_ALVO, **corpo})
    assert resposta.status_code == status, resposta.text
    return resposta.text


async def _montar(http) -> dict:
    await _pedir(http)
    await esperar_o_fundo()
    return await _ler(http)


async def _contar(modelo) -> int:
    async with database.AsyncSessionLocal() as db:
        return await db.scalar(select(func.count()).select_from(modelo))


@pytest.mark.asyncio
async def test_o_roteiro_chega_pronto_na_montagem_mesmo_fora_dos_cortes(banco, ias):
    await _semear(banco, _corte(1, 800, 860))
    async with cliente() as http:
        lido = await _montar(http)
        assert lido["falha"] == ""
        [resumo] = lido["resumos"]
        assert resumo["tema"] == "Resumo: Live de teste"
        assert resumo["passagens"] == 3
        montagem = (await http.get(f"/api/montagens/{resumo['tema_id']}")).json()
    itens = montagem["itens"]
    assert [i["pergunta"] for i in itens] == [i["pergunta"] for i in ROTEIRO]
    assert [i["papel"] for i in itens] == ["abertura", "contexto", "conclusao"]
    assert [round(i["inicio_seg"]) for i in itens] == [500, 0, 250]
    assert itens[1]["fala"].startswith("Esta é a frase 0.")
    assert itens[1]["fala"].rstrip().endswith("Esta é a frase 9.")
    assert itens[0]["titulo_da_live"] == "Live de teste"
    assert montagem["video"] is None  # quem gera o vídeo é o operador
    assert montagem["sem_video"] == []


@pytest.mark.asyncio
async def test_pedir_de_novo_cria_outro_e_nao_toca_no_roteiro_editado(banco, ias):
    await _semear(banco)
    async with cliente() as http:
        [primeiro] = (await _montar(http))["resumos"]
        rota = f"/api/montagens/{primeiro['tema_id']}"
        itens = (await http.get(rota)).json()["itens"]
        editado = {"itens": [{"passagem_id": itens[2]["passagem_id"], "pergunta": "A minha?"}]}
        resposta = await http.put(rota, json=editado)
        assert resposta.status_code == 200, resposta.text
        novo, antigo = (await _montar(http))["resumos"]
        assert antigo["tema_id"] == primeiro["tema_id"]
        assert novo["tema"] == "Resumo: Live de teste (2)"
        assert [i["pergunta"] for i in (await http.get(rota)).json()["itens"]] == ["A minha?"]


@pytest.mark.asyncio
async def test_o_tema_do_operador_com_o_mesmo_nome_fica_como_esta(banco, ias):
    await _semear(
        banco, Tema(id="dele", nome="RESUMO: live de teste", chave="resumo: live de teste")
    )
    async with cliente() as http:
        [resumo] = (await _montar(http))["resumos"]
    assert resumo["tema"] == "Resumo: Live de teste (2)"


@pytest.mark.asyncio
async def test_o_recusado_nao_vai_para_a_ia_e_a_sugestao_sem_revisao_vai(banco, ias):
    await _semear(
        banco,
        _corte(1, 100, 150, "rejeitado"),
        _corte(2, 200, 300, desvios=_tirar(220, 240)),
        _corte(3, 400, 500, "proposto", desvios=_tirar(420, 440)),
        _corte(4, 600, 700, "proposto", desvios=_tirar(620, 640, origem="manual")),
        _corte(5, 750, 850, desvios=_tirar(770, 773)),
        _corte(6, 860, 890, desvios=_tirar(865, 885, origem="juncao")),
    )
    async with cliente() as http:
        await _montar(http)
    prompt = ias.pedidos[0][1]
    lidas = {int(n) for n in re.findall(r"Esta é a frase (\d+)\.", prompt)}
    assert set(range(180)) - lidas == {*range(20, 30), *range(44, 48), *range(124, 128)}


@pytest.mark.asyncio
async def test_a_ia_recebe_o_aprovado_e_os_assuntos_sem_nota_de_ia(banco, ias):
    assunto = AssuntoDaLive(
        id="a",
        projeto_id=_LIVE,
        inicio_seg=0,
        fim_seg=60,
        titulo="O voto",
        origem="claude",
        proposta="{}",
    )
    await _semear(
        banco,
        _corte(1, 0, 50, is_fire=1, score_json='{"hook": 9}'),
        _corte(2, 60, 90, "proposto"),
        assunto,
    )
    async with cliente() as http:
        await _montar(http)
    ia, prompt = ias.pedidos[0]
    assert ia == "claude"
    assert "00:00:00 a 00:00:50: Corte 1 (destaque do operador)" in prompt
    assert "00:00:00 a 00:01:00: O voto" in prompt
    assert "Corte 2" not in prompt and "hook" not in prompt
    assert "de 2 a 3 minutos" in prompt


@pytest.mark.asyncio
async def test_a_resposta_que_nao_serve_volta_uma_vez_com_o_motivo(banco, ias):
    ias.respostas = [[_item(0, 0, "Curta?", "abertura")], ROTEIRO]
    await _semear(banco)
    async with cliente() as http:
        lido = await _montar(http)
    assert len(lido["resumos"]) == 1
    assert "recusada" not in ias.pedidos[0][1]
    assert "tem menos de 10 segundos" in ias.pedidos[1][1]


@pytest.mark.asyncio
async def test_recusada_duas_vezes_nao_grava_nada_e_diz_por_que(banco, ias):
    ias.respostas = [[_item(0, 0, "Curta?", "abertura")]]
    await _semear(banco)
    async with cliente() as http:
        lido = await _montar(http)
        assert len(ias.pedidos) == 2
        assert "tem menos de 10 segundos" in lido["falha"]
        assert lido["resumos"] == [] and not lido["gerando"]
        assert [await _contar(m) for m in (Tema, PassagemGuardada, Montagem)] == [0, 0, 0]
        ias.respostas = [ROTEIRO]
        lido = await _montar(http)
    assert lido["falha"] == "" and len(lido["resumos"]) == 1


@pytest.mark.asyncio
async def test_a_falha_ao_gravar_desfaz_tudo(banco, ias, monkeypatch):
    def quebrar(*_a):
        raise RuntimeError("disco cheio")

    monkeypatch.setattr(resumo_da_live, "montar_itens", quebrar)
    await _semear(banco)
    async with cliente() as http:
        assert (await _montar(http))["falha"] == "disco cheio"
    assert [await _contar(m) for m in (Tema, PassagemGuardada, Montagem)] == [0, 0, 0]


@pytest.mark.asyncio
async def test_com_uma_ia_fora_a_outra_monta(banco, ias):
    ias.quebradas = {"claude": "sem login"}
    await _semear(banco)
    async with cliente() as http:
        lido = await _montar(http)
    assert len(lido["resumos"]) == 1
    assert ias.pedidos[-1][0] == "gemini"


@pytest.mark.asyncio
async def test_enquanto_gera_a_tela_sabe_e_o_segundo_pedido_nao_conta(banco, ias):
    ias.preso = True
    await _semear(banco)
    async with cliente() as http:
        await _pedir(http)
        await _pedir(http)
        await esperar(lambda: ias.pedidos)
        assert (await _ler(http))["gerando"]
        ias.soltar_o_resumo.set()
        await esperar_o_fundo()
        lido = await _ler(http)
    assert not lido["gerando"] and len(lido["resumos"]) == 1


@pytest.mark.asyncio
async def test_cancelado_na_fila_o_botao_volta(banco, ias):
    ias.preso = True
    await _semear(banco)
    async with cliente() as http:
        await _pedir(http)
        for tarefa in list(tasks._background_tasks):
            tarefa.cancel()
        ias.soltar_o_resumo.set()
        await esperar_o_fundo()
        lido = await _ler(http)
    assert not lido["gerando"] and lido["resumos"] == []


@pytest.mark.asyncio
async def test_a_live_removida_na_espera_nao_deixa_resumo(banco, ias):
    ias.preso = True
    await _semear(banco)
    async with cliente() as http:
        await _pedir(http)
        await esperar(lambda: ias.pedidos)
        async with database.AsyncSessionLocal() as db, db.begin():
            await db.delete(await banco.projeto(_LIVE))
        ias.soltar_o_resumo.set()
        await esperar_o_fundo()
    assert "foi removida" in pedido_do_resumo._falhas[_LIVE]
    assert await _contar(Tema) == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("campos", "motivo"),
    [
        ({"status": StatusProjeto.TRANSCREVENDO}, "ainda está sendo preparada"),
        ({"transcricao_raw": "[]"}, "Refazer transcrição"),
        ({"rebaixando_video": 1}, "baixado de novo. Espere"),
        ({"video": False}, "Baixar de novo"),
        ({"montagem": "{}"}, "já foi montado com passagens"),
    ],
)
async def test_sem_o_que_precisa_a_tela_diz_o_motivo_e_a_ia_nao_e_chamada(
    banco, ias, campos, motivo
):
    await _semear(banco, **campos)
    async with cliente() as http:
        assert motivo in (await _ler(http))["impedimento"]
        assert motivo in await _pedir(http, 400)
        assert not (await _ler(http))["gerando"]
    assert ias.pedidos == []


@pytest.mark.asyncio
async def test_a_duracao_pedida_fica_lembrada_e_a_errada_e_recusada(banco, ias):
    await _semear(banco)
    async with cliente() as http:
        lido = await _ler(http)
        assert (lido["duracao_min"], lido["duracao_max"]) == (8, 12)
        assert "2 a 60 minutos" in await _pedir(http, 400, duracao_min=12, duracao_max=8)
        assert "Sobram só 15 min" in await _pedir(http, 400, duracao_min=30, duracao_max=40)
        lido = await _montar(http)
    assert (lido["duracao_min"], lido["duracao_max"]) == (2, 3)


@pytest.mark.asyncio
async def test_a_live_longa_vai_em_partes_e_a_ultima_chamada_monta(banco, ias, monkeypatch):
    monkeypatch.setattr(settings, "claude_analise_max_chars_direto", 3000)
    ias.respostas = [_as_dez_primeiras]
    await _semear(banco)
    async with cliente() as http:
        lido = await _montar(http)
    partes, ultimo = ias.pedidos[:-1], ias.pedidos[-1][1]
    assert len(partes) > 1
    assert f"Esta é a parte 1 de {len(partes)}" in partes[0][1]
    assert "momentos já separados" in ultimo
    assert len(re.findall(r"^\[\d+\] \(", ultimo, re.MULTILINE)) > 10 * (len(partes) - 1)
    assert lido["falha"] == ""
    assert lido["resumos"][0]["passagens"] == 3


def _as_dez_primeiras(prompt: str) -> list[dict]:
    numeros = [int(n) for n in re.findall(r"^\[(\d+)\] \(", prompt, re.MULTILINE)]
    if "Esta é a parte" in prompt:
        return [_item(numeros[0], numeros[:10][-1], "", "contexto")]
    return [
        _item(numeros[i], numeros[i + 9], f"Pergunta {i}?", "desenvolvimento") for i in (0, 10, 20)
    ]


@pytest.mark.asyncio
async def test_live_que_nao_existe(banco, ias):
    async with cliente() as http:
        assert (await http.get("/api/projetos/nada/resumo-da-live")).status_code == 404
        resposta = await http.post("/api/projetos/nada/resumo-da-live", json=_ALVO)
    assert resposta.status_code == 404


@pytest.mark.asyncio
async def test_o_tema_do_resumo_nao_vira_sugestao_de_assunto(banco, ias):
    from app.services import assuntos_da_live

    await _semear(banco, Tema(id="t", nome="Votos", chave="votos"))
    async with cliente() as http:
        await _montar(http)
    async with database.AsyncSessionLocal() as db:
        assert (await assuntos_da_live._ler_a_live(db, _LIVE)).temas == ["Votos"]
