"""O capítulo começa onde a fala começa, e a lista torta se conserta (RN-74).

A bancada é a dos capítulos que seguem o vídeo: o corte vai de 1000 s a 1100 s da live, com
uma fala a cada 5 s. Um ponto a cada 10 s: o 4 é o "Assunto B" (30 s) e o 9, o "Assunto C".
"""

import json

import pytest
from app.domain.compartilhado.erros import PedidoInvalido
from app.domain.corte.capitulos import capitulos_da_descricao
from app.models import Corte, MetadadoCorte, Projeto
from app.routers import metadados as rotas
from app.services import (
    capitulos_do_roteiro,
    capitulos_por_ponto,
    metadados,
    refazer_capitulos,
)
from app.services.metadados import MetadadosService

from tests.services.test_capitulos_do_roteiro import _DO_ROTEIRO, montado
from tests.services.test_capitulos_seguem_o_video import (
    _descricao,
    _editar,
    _linhas,
    bancada,
    corte,
)

__all__ = ["bancada", "corte", "montado"]

_POR_PONTO = [
    {"ponto": 1, "titulo": "Assunto A"},
    {"ponto": 4, "titulo": "Assunto B"},
    {"ponto": 9, "titulo": "Assunto C"},
]
_BOA = ["00:00 Assunto A", "00:30 Assunto B", "01:20 Assunto C"]


def _lugares(*pontos):
    return {"capitulos": [{"capitulo": n, "ponto": p} for n, p in enumerate(pontos, 1)]}


class _Ia:
    """Responde na ordem combinada e guarda os pedidos."""

    def __init__(self):
        self.respostas, self.pedidos = [], []

    async def __call__(self, _provider, prompt, *_a, **_k):
        self.pedidos.append(prompt)
        resposta = self.respostas.pop(0)
        return await resposta() if callable(resposta) else resposta


@pytest.fixture
def ia(corte, monkeypatch):  # noqa: F811
    falsa = _Ia()
    for modulo in (metadados, capitulos_por_ponto, refazer_capitulos):
        monkeypatch.setattr(modulo, "gerar_json", falsa)
    for modulo in (refazer_capitulos, capitulos_do_roteiro, capitulos_por_ponto):
        monkeypatch.setattr(modulo, "AsyncSessionLocal", corte.sessoes)
    monkeypatch.setattr(
        metadados.editorial_scaffolds, "resolver_scaffold", lambda _c: "{transcricao_marcada}"
    )
    return falsa


async def _gerar(ia, *chapters):
    ia.respostas += [{"sinopse": "Corpo", "hashtags": ["x"], "chapters": chapters[0]}]
    ia.respostas += [{"chapters": c} for c in chapters[1:]]
    await MetadadosService.gerar_metadados_via_claude("c1")


async def _com_descricao(bancada, texto, **campos):  # noqa: F811
    async with bancada.sessoes() as db:
        db.add(MetadadoCorte(id="m1", corte_id="c1", descricao_youtube=texto, **campos))
        await db.commit()


async def _na_tela(bancada) -> dict:  # noqa: F811
    async with bancada.sessoes() as db:
        return await rotas.obter_metadado("c1", db)


async def _mudar_o_corte(bancada, **campos):  # noqa: F811
    async with bancada.sessoes() as db:
        corte = await db.get(Corte, "c1")
        for campo, valor in campos.items():
            setattr(corte, campo, valor)
        await db.commit()


# ── A geração: a IA escolhe o ponto, e o código calcula ─────────────────────


@pytest.mark.asyncio
async def test_a_ia_escolhe_o_ponto_e_o_codigo_escreve_o_tempo(corte, ia):
    await corte.gerar_bruto()
    await _gerar(ia, _POR_PONTO)
    assert _linhas(await _descricao(corte)) == _BOA
    (pedido,) = ia.pedidos
    assert "[4] (00:30) fala 1030 fala 1035" in pedido
    # O formato vem depois do texto do canal, que ainda pede horário.
    assert pedido.rindex('"ponto": 14') > pedido.rindex("fala 1095")

    await corte.remover_trecho((1005, 1025))
    await corte.gerar_bruto()
    assert _linhas(await _descricao(corte)) == [
        "00:00 Assunto A",
        "00:10 Assunto B",
        "01:00 Assunto C",
    ]


@pytest.mark.asyncio
async def test_a_fracao_de_segundo_nao_se_perde_na_conta(corte, ia):
    """A fala começa em 1030,9 s. Presa em 1030, a conta depois de remover 20,2 s erraria."""
    async with corte.sessoes() as db:
        projeto = await db.get(Projeto, "p1")
        inicios = [1000, 1030.9, 1080.5]
        projeto.transcricao_raw = json.dumps(
            [{"start": i, "end": i + 8, "texto": f"fala {i}"} for i in inicios]
        )
        await db.commit()
    await corte.gerar_bruto()
    await _gerar(ia, [{**c, "ponto": n} for n, c in enumerate(_POR_PONTO, 1)])
    assert _linhas(await _descricao(corte)) == _BOA
    await corte.remover_trecho((1010, 1030.2))
    await corte.gerar_bruto()
    # 30,9 - 20,2 = 10,7: a partir da linha escrita (30) daria 00:09.
    assert _linhas(await _descricao(corte))[1:] == ["00:10 Assunto B", "01:00 Assunto C"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "torta",
    [
        [{"ponto": 1, "titulo": "A"}, {"ponto": 4, "titulo": "B"}, {"ponto": 99, "titulo": "C"}],
        [{"inicio": i, "titulo": i} for i in ("00:00", "00:30", "05:00")],
        [{"ponto": 1, "titulo": "A"}, {"ponto": 9, "titulo": "B"}, {"ponto": 4, "titulo": "C"}],
    ],
    ids=["ponto que não existe", "horário depois do fim", "fora de ordem"],
)
async def test_lista_torta_da_ia_e_pedida_de_novo_uma_vez(corte, ia, torta):
    await corte.gerar_bruto()
    await _gerar(ia, torta, _POR_PONTO)
    assert _linhas(await _descricao(corte)) == _BOA
    assert "não serviu" in ia.pedidos[1] and "Títulos, sinopse" in ia.pedidos[1]


@pytest.mark.asyncio
async def test_errando_duas_vezes_a_descricao_sai_sem_capitulos_e_a_tela_diz(corte, ia):
    await corte.gerar_bruto()
    torta = [{**c, "ponto": 50 + n} for n, c in enumerate(_POR_PONTO)]
    await _gerar(ia, torta, torta)
    assert capitulos_da_descricao(await _descricao(corte)) == []
    tela = await _na_tela(corte)
    assert "o ponto 50 não existe" in tela["avisos_dos_capitulos"][0]
    assert not tela["capitulos_a_consertar"]


@pytest.mark.asyncio
async def test_a_fala_que_muda_enquanto_a_ia_pensa_nao_troca_os_pontos(corte, ia):
    async def pensa():
        await corte.remover_trecho((1005, 1025))
        await corte.gerar_bruto()
        return {"sinopse": "Corpo", "chapters": _POR_PONTO}

    await corte.gerar_bruto()
    ia.respostas = [pensa]
    await MetadadosService.gerar_metadados_via_claude("c1")
    assert _linhas(await _descricao(corte))[1:] == ["00:10 Assunto B", "01:00 Assunto C"]


# ── O resultado colado à mão ────────────────────────────────────────────────


async def _colar(bancada, **corpo):  # noqa: F811
    async with bancada.sessoes() as db:
        await rotas.importar_meta("c1", rotas.ImportarMetaRequest(sinopse="Corpo", **corpo), db)


@pytest.mark.asyncio
async def test_o_prompt_manual_leva_os_pontos_e_a_resposta_colada_volta_com_eles(corte, ia):
    await corte.gerar_bruto()
    manual = await MetadadosService.montar_prompt_meta("c1")
    versao = manual["formato_esperado"]["versao_da_fala"]
    assert "[4] (00:30) fala 1030" in manual["prompt"] and versao in manual["prompt"]
    await _colar(corte, chapters=_POR_PONTO, versao_da_fala=versao)
    assert _linhas(await _descricao(corte)) == _BOA

    await corte.remover_trecho((1005, 1025))
    await corte.gerar_bruto()
    assert _linhas(await _descricao(corte))[1:] == ["00:10 Assunto B", "01:00 Assunto C"]
    # O número do ponto é o da fala antiga: agora apontaria para outro assunto.
    await _colar(corte, chapters=_POR_PONTO, versao_da_fala=versao)
    assert _linhas(await _descricao(corte)) == []
    assert "mudou depois que o prompt" in (await _na_tela(corte))["avisos_dos_capitulos"][0]
    assert ia.pedidos == []


@pytest.mark.asyncio
async def test_colado_no_formato_antigo_vai_para_a_fala_mais_perto(corte, ia):
    await corte.gerar_bruto()
    chapters = [
        {"inicio": i, "titulo": t} for i, t in (("0:00", "A"), ("00:33", "B"), ("01:18", "C"))
    ]
    await _colar(corte, chapters=chapters)
    assert _linhas(await _descricao(corte)) == ["00:00 A", "00:30 B", "01:20 C"]


@pytest.mark.asyncio
async def test_colado_sem_capitulos_continua_valendo(corte, ia):
    await corte.gerar_bruto()
    await _colar(corte)
    assert _linhas(await _descricao(corte)) == []
    assert (await _na_tela(corte))["avisos_dos_capitulos"] == []


# ── A lista que já estava torta ─────────────────────────────────────────────

_TEXTO = "Corpo com  dois espaços. Debate às 20:00.\r\n\r\n{}\r\n\r\nP.S. do operador  "


def _texto(*linhas):
    return _TEXTO.format("\r\n".join(linhas))


@pytest.mark.asyncio
async def test_a_lista_de_antes_do_registro_se_conserta_e_so_as_linhas_mudam(corte, ia):
    await corte.gerar_bruto()
    await _com_descricao(corte, _texto("00:00 Um", "00:44 Dois", "07:10 Três"))
    assert (await _na_tela(corte))["capitulos_a_consertar"]
    ia.respostas = [_lugares(1, 4, 9)]
    assert await rotas.consertar_capitulos("c1") == {"consertou": True}
    assert await _descricao(corte) == _texto("00:00 Um", "00:30 Dois", "01:20 Três")
    assert "2. Dois" in ia.pedidos[0]

    tela = await _na_tela(corte)
    assert not tela["capitulos_a_consertar"] and tela["avisos_dos_capitulos"] == []
    assert await rotas.consertar_capitulos("c1") == {"consertou": False}
    assert len(ia.pedidos) == 1
    # Dali em diante segue o vídeo como as outras.
    await corte.remover_trecho((1005, 1025))
    await corte.gerar_bruto()
    assert await _descricao(corte) == _texto("00:00 Um", "00:10 Dois", "01:00 Três")


@pytest.mark.asyncio
async def test_o_capitulo_depois_do_fim_se_conserta_e_as_linhas_boas_ficam(corte, ia):
    """O caso relatado. A linha que o operador pôs em 00:37 está boa, e não é trocada."""
    await corte.gerar_bruto()
    await _gerar(ia, _POR_PONTO)
    await _editar(
        corte, lambda d: d.replace("00:30 Assunto B", "00:37 Do operador").replace("01:20", "02:20")
    )
    tela = await _na_tela(corte)
    assert "começa depois do fim do vídeo" in tela["avisos_dos_capitulos"][0]
    assert tela["capitulos_a_consertar"]
    ia.respostas = [_lugares(1, 3, 9)]
    await rotas.consertar_capitulos("c1")
    linhas = _linhas(await _descricao(corte))
    assert linhas == ["00:00 Assunto A", "00:37 Do operador", "01:20 Assunto C"]


@pytest.mark.asyncio
async def test_o_corte_mexido_depois_do_bruto_nao_desloca_as_linhas_boas(corte, ia):
    await corte.gerar_bruto()
    await _gerar(ia, _POR_PONTO)
    await _editar(corte, lambda d: d.replace("01:20", "02:20"))
    await corte.remover_trecho((1005, 1025))
    # A fala já é a do bruto que vem: o Assunto C está no ponto 7 (60 s) dela.
    ia.respostas = [_lugares(1, 2, 7)]
    await rotas.consertar_capitulos("c1")
    assert _linhas(await _descricao(corte)) == _BOA
    await corte.gerar_bruto()
    assert _linhas(await _descricao(corte))[1:] == ["00:10 Assunto B", "01:00 Assunto C"]


@pytest.mark.asyncio
async def test_a_lista_boa_editada_pelo_operador_nao_e_paga_nem_trocada(corte, ia):
    await corte.gerar_bruto()
    await _gerar(ia, _POR_PONTO)
    await _editar(corte, lambda d: d.replace("00:30 Assunto B", "00:41 Do operador"))
    antes = await _descricao(corte)
    assert not (await _na_tela(corte))["capitulos_a_consertar"]
    assert await rotas.consertar_capitulos("c1") == {"consertou": False}
    assert await _descricao(corte) == antes and len(ia.pedidos) == 1


@pytest.mark.asyncio
async def test_o_conserto_que_nao_deu_nao_e_pago_de_novo(corte, ia):
    await corte.gerar_bruto()
    texto = _texto("00:00 Um", "00:44 Dois", "07:10 Três")
    await _com_descricao(corte, texto)
    ia.respostas = [_lugares(1, 9, 4)]
    assert await rotas.consertar_capitulos("c1") == {"consertou": False}
    assert await _descricao(corte) == texto
    tela = await _na_tela(corte)
    assert "fora de ordem" in tela["conserto_que_nao_deu"] and not tela["capitulos_a_consertar"]
    await rotas.consertar_capitulos("c1")
    assert len(ia.pedidos) == 1
    # Linhas novas são outra lista: valem outra tentativa.
    await _editar(corte, lambda d: d.replace("07:10", "08:10"))
    assert (await _na_tela(corte))["capitulos_a_consertar"]


@pytest.mark.asyncio
async def test_o_que_o_operador_digita_enquanto_a_ia_pensa_fica(corte, ia):
    await corte.gerar_bruto()
    await _com_descricao(corte, _texto("00:00 Um", "00:44 Dois", "07:10 Três"))
    escrito = _texto("00:00 Um", "00:50 Dois", "01:10 Três")

    async def pensa():
        await _editar(corte, lambda _d: escrito)
        return _lugares(1, 4, 9)

    ia.respostas = [pensa]
    assert await rotas.consertar_capitulos("c1") == {"consertou": False}
    assert await _descricao(corte) == escrito


@pytest.mark.asyncio
async def test_a_tela_aberta_antes_do_conserto_nao_traz_as_linhas_tortas_de_volta(corte, ia):
    await corte.gerar_bruto()
    na_tela = _texto("00:00 Um", "00:44 Dois", "07:10 Três")
    await _com_descricao(corte, na_tela)
    ia.respostas = [_lugares(1, 4, 9)]
    await rotas.consertar_capitulos("c1")
    async with corte.sessoes() as db:
        pedido = rotas.AtualizarMetadadoRequest(descricao_youtube=na_tela + "fim")
        await rotas.atualizar_metadado("c1", pedido, db)
    assert await _descricao(corte) == _texto("00:00 Um", "00:30 Dois", "01:20 Três") + "fim"


@pytest.mark.asyncio
@pytest.mark.parametrize("motivo", ["publicado", "sem fala"])
async def test_o_que_nao_se_conserta_sozinho(corte, ia, motivo):
    await corte.gerar_bruto()
    await _com_descricao(corte, _texto("00:00 Um", "00:44 Dois", "07:10 Três"))
    campos = {"youtube_video_id": "v"} if motivo == "publicado" else {"transcricao_final": "[]"}
    await _mudar_o_corte(corte, **campos)
    assert not (await _na_tela(corte))["capitulos_a_consertar"]


@pytest.mark.asyncio
async def test_o_aviso_nao_mede_a_lista_pelo_bruto_errado(corte, ia):
    """Bruto antigo, mais curto que a fala de agora: a lista é do próximo, e está certa."""
    await corte.gerar_bruto()
    await _mudar_o_corte(corte, layout_na_live="")
    async with corte.sessoes() as db:
        bruto = (await db.get(Corte, "c1")).arquivo_clip_path
    for registro in (corte.projetos / "p1").rglob(f"{bruto.rsplit('/')[-1].split('.')[0]}*json"):
        registro.unlink()
    await _mudar_o_corte(corte, duracao_clip_seg=50.0)
    await _gerar(ia, _POR_PONTO)
    assert (await _na_tela(corte))["avisos_dos_capitulos"] == []


# ── "Refazer capítulos" ─────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_refazer_troca_a_lista_e_so_ela_e_da_para_desfazer(corte, ia):
    await corte.gerar_bruto()
    antes = _texto("00:00 Um", "00:44 Dois")
    await _com_descricao(corte, antes)
    ia.respostas = [{"chapters": _POR_PONTO}]
    await rotas.refazer_os_capitulos("c1")
    assert await _descricao(corte) == _texto(*_BOA)
    async with corte.sessoes() as db:
        volta = rotas.AtualizarMetadadoRequest(descricao_youtube=antes)
        await rotas.atualizar_metadado("c1", volta, db)
    assert await _descricao(corte) == antes


@pytest.mark.asyncio
async def test_refazer_na_descricao_sem_lista(corte, ia):
    await corte.gerar_bruto()
    await _com_descricao(corte, "Só o corpo")
    ia.respostas = [{"chapters": _POR_PONTO}]
    await rotas.refazer_os_capitulos("c1")
    assert await _descricao(corte) == "Só o corpo\n\nCapítulos:\n" + "\n".join(_BOA)


@pytest.mark.asyncio
@pytest.mark.parametrize("chapters", [[], None, [{**c, "ponto": 77} for c in _POR_PONTO]])
async def test_refazer_que_nao_serve_deixa_a_lista_de_antes(corte, ia, chapters):
    await corte.gerar_bruto()
    antes = _texto("00:00 Um", "00:44 Dois")
    await _com_descricao(corte, antes)
    ia.respostas = [{"chapters": chapters}]
    with pytest.raises(PedidoInvalido):
        await rotas.refazer_os_capitulos("c1")
    assert await _descricao(corte) == antes


@pytest.mark.asyncio
async def test_dois_pedidos_ao_mesmo_tempo_pagam_um(corte, ia):
    await corte.gerar_bruto()
    await _com_descricao(corte, _texto("00:00 Um", "00:44 Dois", "07:10 Três"))

    async def pensa():
        with pytest.raises(PedidoInvalido, match="sendo gerados"):
            await rotas.refazer_os_capitulos("c1")
        return _lugares(1, 4, 9)

    ia.respostas = [pensa]
    await rotas.consertar_capitulos("c1")
    assert len(ia.pedidos) == 1


# ── O vídeo montado (RN-77) ─────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_no_video_montado_refazer_usa_o_roteiro_e_nao_paga_ia(montado, ia):
    await montado.montar()
    await _com_descricao(montado, _texto("00:00 Um", "00:44 Dois"))
    await rotas.refazer_os_capitulos("c1")
    assert await _descricao(montado) == _texto(*_DO_ROTEIRO)
    assert ia.pedidos == []


@pytest.mark.asyncio
async def test_as_perguntas_com_o_tempo_torto_se_consertam_sem_ia(montado, ia):
    await montado.montar()
    await _com_descricao(montado, _texto("00:00 O que é?", "00:20 Por quê?", "09:00 E daí?"))
    await rotas.consertar_capitulos("c1")
    assert await _descricao(montado) == _texto(*_DO_ROTEIRO)
    assert ia.pedidos == []


@pytest.mark.asyncio
async def test_no_montado_a_lista_torta_da_ia_nao_e_pedida_de_novo(montado, ia):
    await montado.montar()
    await _gerar(ia, [{**c, "ponto": 77} for c in _POR_PONTO])
    assert _linhas(await _descricao(montado)) == _DO_ROTEIRO
    assert (await _na_tela(montado))["avisos_dos_capitulos"] == []


# ── O conserto não tira capítulo nem troca título ───────────────────────────


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "resposta",
    [
        _lugares(1, 4, None, 9),
        {"capitulos": [{"capitulo": n, "ponto": p} for n, p in ((1, 1), (2, 4), (4, 9))]},
        _lugares(1, 4, 5, 10),
    ],
    ids=["a IA não achou um", "a IA esqueceu um", "um ficaria com menos de 10 s"],
)
async def test_sem_lugar_para_todos_a_lista_fica_como_esta(corte, ia, resposta):  # noqa: F811
    async with corte.sessoes() as db:
        projeto = await db.get(Projeto, "p1")
        # Um ponto a cada 5 s, para dois capítulos caberem perto demais.
        projeto.transcricao_raw = json.dumps(
            [{"start": s, "end": s + 5, "texto": f"fala {s}."} for s in range(1000, 1100, 5)]
        )
        await db.commit()
    await corte.gerar_bruto()
    antes = _texto("00:00 Um", "00:44 Dois", "01:30 Do operador", "07:10 Quatro")
    await _com_descricao(corte, antes)
    ia.respostas = [resposta]
    assert await rotas.consertar_capitulos("c1") == {"consertou": False}
    assert await _descricao(corte) == antes
    tela = await _na_tela(corte)
    assert tela["conserto_que_nao_deu"] and not tela["capitulos_a_consertar"]


@pytest.mark.asyncio
async def test_o_titulo_do_operador_volta_igual(corte, ia):  # noqa: F811
    await corte.gerar_bruto()
    titulos = ["- Um  (com 20:00 no meio)", "“Dois” — é?", "3º: três 🔥"]
    tempos = ("00:00", "00:44", "07:10")
    await _com_descricao(corte, _texto(*map(" ".join, zip(tempos, titulos, strict=True))))
    ia.respostas = [_lugares(1, 4, 9)]
    await rotas.consertar_capitulos("c1")
    certos = ("00:00", "00:30", "01:20")
    assert await _descricao(corte) == _texto(*map(" ".join, zip(certos, titulos, strict=True)))


# ── A lista que o operador escreve é dele ───────────────────────────────────


async def _salvar_na_tela(bancada, texto):  # noqa: F811
    async with bancada.sessoes() as db:
        pedido = rotas.AtualizarMetadadoRequest(descricao_youtube=texto)
        await rotas.atualizar_metadado("c1", pedido, db)


@pytest.mark.asyncio
async def test_a_lista_escrita_a_mao_onde_nao_havia_nenhuma_nao_e_refeita(corte, ia):  # noqa: F811
    await corte.gerar_bruto()
    await _gerar(ia, [])
    dele = "\n\n00:00 Um\n00:33 Dois\n00:52 Meu\n01:21 Quatro"
    await _salvar_na_tela(corte, await _descricao(corte) + dele)
    assert not (await _na_tela(corte))["capitulos_a_consertar"]
    assert await rotas.consertar_capitulos("c1") == {"consertou": False}
    assert (await _descricao(corte)).endswith(dele) and len(ia.pedidos) == 1
    # E segue o vídeo como as outras: saem 20 s antes do 00:33.
    await corte.remover_trecho((1005, 1025))
    await corte.gerar_bruto()
    assert _linhas(await _descricao(corte)) == [
        "00:00 Um",
        "00:13 Dois",
        "00:32 Meu",
        "01:01 Quatro",
    ]


@pytest.mark.asyncio
async def test_desfazer_o_refazer_devolve_tambem_o_que_se_sabia_da_lista(corte, ia):  # noqa: F811
    await corte.gerar_bruto()
    antes = _texto("00:00 Um", "00:44 Dois", "01:10 Três")
    await _com_descricao(corte, antes)
    ia.respostas = [{"chapters": _POR_PONTO}]
    await rotas.refazer_os_capitulos("c1")
    assert not (await _na_tela(corte))["capitulos_a_consertar"]
    await _salvar_na_tela(corte, antes)
    assert await _descricao(corte) == antes
    # Continua sem registro: ninguém passou a saber em que tempo ela está.
    assert (await _na_tela(corte))["capitulos_a_consertar"]


# ── IA paga uma vez só, e nada do que veio se perde ─────────────────────────


@pytest.mark.asyncio
@pytest.mark.parametrize("erro", [ValueError("JSON inválido"), RuntimeError("IA fora")])
async def test_o_segundo_pedido_que_falha_nao_perde_o_primeiro(corte, ia, erro):  # noqa: F811
    async def cai():
        raise erro

    await corte.gerar_bruto()
    torta = [{**c, "ponto": 99} for c in _POR_PONTO]
    ia.respostas = [{"sinopse": "Corpo", "hashtags": ["x"], "chapters": torta}, cai]
    await MetadadosService.gerar_metadados_via_claude("c1")
    assert "Corpo" in await _descricao(corte)
    assert (await _na_tela(corte))["avisos_dos_capitulos"]


@pytest.mark.asyncio
async def test_completar_com_a_descricao_ja_escrita_nao_pede_capitulos_de_novo(corte, ia):  # noqa: F811
    await corte.gerar_bruto()
    await _com_descricao(corte, "A do operador")
    await _gerar(ia, [{**c, "ponto": 99} for c in _POR_PONTO])
    assert await _descricao(corte) == "A do operador" and len(ia.pedidos) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("erro", "tenta_de_novo"),
    [(ValueError("Resposta JSON inválida"), False), (RuntimeError("IA fora do ar"), True)],
)
async def test_so_a_ia_que_nem_respondeu_e_chamada_de_novo(corte, ia, erro, tenta_de_novo):  # noqa: F811
    async def cai():
        raise erro

    await corte.gerar_bruto()
    await _com_descricao(corte, _texto("00:00 Um", "00:44 Dois", "07:10 Três"))
    ia.respostas = [cai]
    try:
        await rotas.consertar_capitulos("c1")
    except RuntimeError:
        assert tenta_de_novo
    assert (await _na_tela(corte))["capitulos_a_consertar"] is tenta_de_novo


@pytest.mark.asyncio
async def test_o_bruto_novo_nao_faz_pagar_de_novo_o_que_ja_nao_deu(corte, ia):  # noqa: F811
    await corte.gerar_bruto()
    await _gerar(ia, _POR_PONTO)
    await _editar(corte, lambda d: d.replace("01:20", "02:20"))
    ia.respostas = [_lugares(1, 4, None)]
    await rotas.consertar_capitulos("c1")
    await corte.remover_trecho((1005, 1025))
    await corte.gerar_bruto()
    assert not (await _na_tela(corte))["capitulos_a_consertar"]


@pytest.mark.asyncio
async def test_fala_sem_tempo_nao_da_erro_a_cada_abertura(corte, ia):  # noqa: F811
    await corte.gerar_bruto()
    await _com_descricao(corte, _texto("00:00 Um", "00:44 Dois", "07:10 Três"))
    await _mudar_o_corte(corte, transcricao_final='[{"texto": "sem tempo"}]')
    assert not (await _na_tela(corte))["capitulos_a_consertar"]


# ── O bruto atrasado, e o Desfazer depois de mais de uma troca ──────────────


@pytest.mark.asyncio
async def test_capitulo_que_o_bruto_ainda_nao_mostra_nao_sai_da_lista(corte, ia):  # noqa: F811
    """O operador devolveu o trecho e ainda não gerou o bruto: a IA já acha a fala dele."""
    await corte.remover_trecho((1040, 1060))
    await corte.gerar_bruto()
    antes = _texto("00:00 Um", "00:20 Dois", "00:42 Meu", "01:10 Quatro")
    await _com_descricao(corte, antes)
    await corte.remover_trecho()
    ia.respostas = [_lugares(1, 3, 5, 7)]
    assert await rotas.consertar_capitulos("c1") == {"consertou": False}
    assert await _descricao(corte) == antes
    assert '"Meu"' in (await _na_tela(corte))["conserto_que_nao_deu"]


async def _com_conserto_que_nao_deu(bancada, ia):  # noqa: F811
    await bancada.gerar_bruto()
    antes = _texto("00:00 Um", "00:44 Dois", "01:10 Três")
    await _com_descricao(bancada, antes)
    ia.respostas = [_lugares(1, None, 9)]
    await rotas.consertar_capitulos("c1")
    assert (await _na_tela(bancada))["conserto_que_nao_deu"]
    return antes


async def _refazer(ia, vez):
    ia.respostas = [{"chapters": [{**c, "titulo": f"{c['titulo']} {vez}"} for c in _POR_PONTO]}]
    await rotas.refazer_os_capitulos("c1")


@pytest.mark.asyncio
@pytest.mark.parametrize("primeiro", ["refazer", "regerar"])
async def test_a_volta_a_lista_mais_antiga_lembra_que_o_tempo_nao_e_certo(corte, ia, primeiro):  # noqa: F811
    antes = await _com_conserto_que_nao_deu(corte, ia)
    if primeiro == "refazer":
        await _refazer(ia, 1)
    else:
        ia.respostas = [{"sinopse": "Corpo", "chapters": _POR_PONTO}]
        await MetadadosService.gerar_metadados_via_claude("c1", substituir=True)
    await _refazer(ia, 2)
    assert not (await _na_tela(corte))["conserto_que_nao_deu"]
    await _salvar_na_tela(corte, antes)
    assert await _descricao(corte) == antes
    assert (await _na_tela(corte))["conserto_que_nao_deu"]


@pytest.mark.asyncio
async def test_a_lista_que_volta_depois_de_um_bruto_novo_vem_no_tempo_dele(corte, ia):  # noqa: F811
    await corte.gerar_bruto()
    await _gerar(ia, _POR_PONTO)
    antes = await _descricao(corte)
    await _refazer(ia, 1)
    await corte.remover_trecho((1005, 1025))
    await corte.gerar_bruto()
    await _salvar_na_tela(corte, antes)
    assert _linhas(await _descricao(corte)) == [
        "00:00 Assunto A",
        "00:10 Assunto B",
        "01:00 Assunto C",
    ]


@pytest.mark.asyncio
async def test_refazer_muitas_vezes_nao_incha_o_registro(corte, ia):  # noqa: F811
    await _com_conserto_que_nao_deu(corte, ia)
    tamanhos = []
    for vez in range(10, 60):
        await _refazer(ia, vez)
        async with corte.sessoes() as db:
            tamanhos.append(len((await db.get(MetadadoCorte, "m1")).capitulos_na_live))
    assert tamanhos[-1] == tamanhos[-10] < 12_000


# ── O que a tela diz do conserto que não deu ────────────────────────────────


@pytest.mark.asyncio
async def test_sem_lista_nenhuma_a_tela_nao_fala_dos_capitulos_que_havia(corte, ia):  # noqa: F811
    await _com_conserto_que_nao_deu(corte, ia)
    await _salvar_na_tela(corte, "Só o texto")
    tela = await _na_tela(corte)
    assert not tela["avisos_dos_capitulos"] and not tela["conserto_que_nao_deu"]


@pytest.mark.asyncio
async def test_corrigir_o_titulo_nao_faz_o_tempo_passar_por_certo(corte, ia):  # noqa: F811
    antes = await _com_conserto_que_nao_deu(corte, ia)
    await _salvar_na_tela(corte, antes.replace("Dois", "Doiss"))
    tela = await _na_tela(corte)
    # E não se paga de novo por uma letra.
    assert tela["conserto_que_nao_deu"] and not tela["capitulos_a_consertar"]
    await _salvar_na_tela(corte, antes.replace("00:44", "00:33"))
    assert not (await _na_tela(corte))["conserto_que_nao_deu"]


@pytest.mark.asyncio
async def test_a_segunda_resposta_sem_a_lista_nao_esconde_o_motivo(corte, ia):  # noqa: F811
    await corte.gerar_bruto()
    ia.respostas = [
        {"sinopse": "Corpo", "chapters": [{**c, "ponto": 99} for c in _POR_PONTO]},
        {"outra": "coisa"},
    ]
    await MetadadosService.gerar_metadados_via_claude("c1")
    assert "o ponto 99 não existe" in (await _na_tela(corte))["avisos_dos_capitulos"][0]
