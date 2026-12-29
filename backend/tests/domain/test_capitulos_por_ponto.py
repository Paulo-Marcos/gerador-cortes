"""A IA escolhe um ponto da fala; o segundo do capítulo é o dessa fala (RN-74)."""

import pytest
from app.domain.corte.capitulos import (
    Capitulo,
    CapituloNaLive,
    capitulos_mostrados,
    por_capitulos,
    prender_a_live,
)
from app.domain.corte.capitulos_por_ponto import (
    CapitulosRecusados,
    ler_capitulos,
    ler_lugares,
    linhas_firmes,
)
from app.domain.corte.pontos_da_fala import (
    Ponto,
    pedido_dos_capitulos,
    pontos_da_fala,
    versao_da_fala,
)

# Um ponto a cada 20 s, com fração: 0.4, 20.4, ... 180.4.
_PONTOS = [Ponto(n, 20.0 * (n - 1) + 0.4, f"fala {n}") for n in range(1, 11)]
_FIM = 200.0


def _ler(*itens, fim=_FIM, **opcoes):
    chapters = [{**item, "titulo": f"T{i}"} for i, item in enumerate(itens)]
    return [m.inicio_seg for m in ler_capitulos(chapters, _PONTOS, fim, **opcoes)]


# ── Os pontos ───────────────────────────────────────────────────────────────


def _fala(*partes):
    return [{"start": i, "end": f, "texto": t} for i, f, t in partes]


def test_o_ponto_fecha_na_frase_na_pausa_ou_no_maximo():
    fala = _fala(
        (0, 3, "Curta."),
        (3, 6, "Fim de frase."),
        (6, 9, "sem ponto"),
        (9, 11.2, "antes da pausa"),
        (12, 15, "depois dela"),
        (15, 18, "segue"),
        (18, 21, "segue"),
        (21, 24, "segue"),
        (24, 27, "passou do máximo"),
    )
    assert [p.inicio_seg for p in pontos_da_fala(fala)] == [0, 6, 12, 24]


def test_a_frase_que_comeca_no_meio_da_legenda_tem_o_seu_ponto():
    palavras = [
        {"texto": t, "inicio_seg": s}
        for t, s in (("Acabou", 0.0), ("aqui.", 5.5), ("Agora", 6.3), ("outro", 6.8))
    ]
    (primeiro, segundo) = pontos_da_fala(
        [{"start": 0, "end": 8, "texto": "x", "palavras": palavras}]
    )
    assert (primeiro.texto, segundo.inicio_seg, segundo.texto) == (
        "Acabou aqui.",
        6.3,
        "Agora outro",
    )


@pytest.mark.parametrize(
    "torto", [None, "x", [], [None, {"start": "?", "texto": "a"}, {"start": 1}]]
)
def test_fala_ilegivel_nao_tem_ponto(torto):
    assert pontos_da_fala(torto) == []
    assert pedido_dos_capitulos([]) == ""


def test_nenhuma_palavra_some_dos_pontos():
    fala = _fala(*((s, s + 3, f"fala{s}") for s in range(0, 300, 3)))
    lido = " ".join(p.texto for p in pontos_da_fala(fala)).split()
    assert lido == [f"fala{s}" for s in range(0, 300, 3)]


def test_a_versao_muda_com_a_fala():
    assert versao_da_fala(_PONTOS) == versao_da_fala(list(_PONTOS))
    assert versao_da_fala(_PONTOS) != versao_da_fala(_PONTOS[1:])


# ── A resposta da IA ────────────────────────────────────────────────────────


def test_o_segundo_e_o_da_fala_e_o_primeiro_e_zero():
    assert _ler({"ponto": 1}, {"ponto": 4}, {"ponto": "8"}) == [0.0, 60.4, 140.4]


@pytest.mark.parametrize(
    ("itens", "motivo"),
    [
        ([{"ponto": 1}, {"ponto": 4}, {"ponto": 11}], "não existe"),
        ([{"ponto": 1}, {"ponto": 0}, {"ponto": 4}], "não existe"),
        ([{"ponto": 1}, {"ponto": True}, {"ponto": 4}], "não existe"),
        ([{"ponto": 1}, {"ponto": 6}, {"ponto": 4}], "fora de ordem"),
        ([{"ponto": 1}, {"ponto": 4}, {"ponto": 4}], "fora de ordem"),
        ([{"ponto": 3}, {"ponto": 5}, {"ponto": 7}], "sem capítulo"),
        ([{"ponto": 1}, {}, {"ponto": 4}], "não disse onde"),
        ([{"inicio": "00:00"}, {"inicio": "00:33"}, {"inicio": "01:00"}], "nenhuma fala"),
        ([{"inicio": "00:00"}, {"inicio": "01:00"}, {"inicio": "09:00"}], "nenhuma fala"),
    ],
)
def test_lista_com_um_erro_e_recusada_inteira(itens, motivo):
    with pytest.raises(CapitulosRecusados, match=motivo):
        _ler(*itens)


def test_ponto_depois_do_fim_do_video_e_recusado():
    with pytest.raises(CapitulosRecusados, match="depois do fim"):
        _ler({"ponto": 1}, {"ponto": 4}, {"ponto": 8}, fim=140.0)


def test_capitulo_sem_titulo_e_recusado():
    with pytest.raises(CapitulosRecusados, match="sem título"):
        ler_capitulos([{"ponto": 1, "titulo": " "}], _PONTOS, _FIM)


def test_a_quebra_no_titulo_nao_vira_outra_linha():
    chapters = [{"ponto": p, "titulo": "Um\n00:05 dois"} for p in (1, 4, 8)]
    assert {m.titulo for m in ler_capitulos(chapters, _PONTOS, _FIM)} == {"Um 00:05 dois"}


@pytest.mark.parametrize("vazio", [None, []])
def test_sem_capitulos_nao_e_erro(vazio):
    assert ler_capitulos(vazio, _PONTOS, _FIM) == []


def test_o_ultimo_curto_se_junta_ao_anterior():
    pontos = [1, 4, 6, 10]
    assert _ler(*({"ponto": p} for p in pontos), fim=185.0) == [0.0, 60.4, 100.4]


def test_o_formato_antigo_vale_na_marca_exata_e_o_colado_na_fala_mais_perto():
    itens = [{"inicio": i} for i in ("00:00", "01:00", "02:00")]
    assert _ler(*itens) == [0.0, 60.4, 120.4]
    itens = [{"inicio": i} for i in ("00:00", "01:05", "02:07")]
    assert _ler(*itens, colado=True) == [0.0, 60.4, 120.4]
    with pytest.raises(CapitulosRecusados):
        _ler({"inicio": "00:00"}, {"inicio": "01:00"}, {"inicio": "59:00"}, colado=True)


# ── O conserto ──────────────────────────────────────────────────────────────


def test_os_lugares_dos_titulos_que_ja_existem():
    resposta = {"capitulos": [{"capitulo": 1, "ponto": 1}, {"capitulo": 2, "ponto": None}]}
    assert ler_lugares(resposta, 2, _PONTOS) == {0: 0.4}


@pytest.mark.parametrize(
    "itens",
    [
        None,
        [{"capitulo": 3, "ponto": 1}],
        [{"capitulo": 1, "ponto": 1}, {"capitulo": 1, "ponto": 2}],
        [{"capitulo": 1, "ponto": 99}],
    ],
)
def test_lugar_de_capitulo_que_nao_esta_na_lista_e_recusado(itens):
    with pytest.raises(CapitulosRecusados):
        ler_lugares({"capitulos": itens}, 2, _PONTOS)


@pytest.mark.parametrize(
    ("inicios", "firmes"),
    [
        ([0, 30, 60], {0, 1, 2}),
        ([0, 30, 500], {0, 1}),
        ([0, 90, 30, 60], {0, 2, 3}),
        ([0, 30, 34, 60], {0, 1, 3}),
        ([0, 30, 95], {0, 1}),
    ],
    ids=["boa", "depois do fim", "fora de ordem", "curto", "último curto"],
)
def test_as_linhas_que_ja_servem_ficam(inicios, firmes):
    assert linhas_firmes([Capitulo(i, "T") for i in inicios], 100.0) == firmes


# ── A lista no vídeo ────────────────────────────────────────────────────────


def test_o_capitulo_que_encolheu_sai_da_lista_e_volta():
    presos = [
        CapituloNaLive("A", ((0.0, 30.0),)),
        CapituloNaLive("B", ((30.0, 60.0),)),
        CapituloNaLive("C", ((60.0, 100.0),)),
        CapituloNaLive("D", ((100.0, 150.0),)),
    ]
    encolhido = [(0.0, 34.0), (60.0, 150.0)]
    linhas = capitulos_mostrados(presos, encolhido)
    assert linhas == [Capitulo(0, "A"), Capitulo(34, "C"), Capitulo(74, "D")]
    # A lista de agora é a que os presos dão: nada se perde.
    assert prender_a_live(linhas, encolhido, presos) == presos
    assert capitulos_mostrados(presos, [(0.0, 150.0)])[1] == Capitulo(30, "B")


def test_primeiro_curto_cede_o_zero_ao_seguinte():
    presos = [
        CapituloNaLive("A", ((0.0, 5.0),)),
        CapituloNaLive("B", ((5.0, 60.0),)),
    ]
    assert capitulos_mostrados(presos, [(0.0, 60.0)]) == [Capitulo(0, "B")]


def test_a_lista_nova_entra_antes_dos_creditos_ou_no_fim():
    novos = [Capitulo(0, "A"), Capitulo(30, "B")]
    lista = "Capítulos:\n00:00 A\n00:30 B"
    texto = "Corpo  \n\nCréditos do canal\nlink\n\n#x"
    assert por_capitulos(texto, novos, "Créditos do canal\noutro link") == (
        f"Corpo  \n\n{lista}\n\nCréditos do canal\nlink\n\n#x"
    )
    assert por_capitulos("Corpo", novos, "Créditos") == f"Corpo\n\n{lista}"
    assert por_capitulos("Corpo\n00:00 X\n00:20 Y\nfim", novos) == "Corpo\n00:00 A\n00:30 B\nfim"
