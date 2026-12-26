"""Os capítulos na descrição: achar, conferir e reescrever só as linhas deles (RN-74)."""

import pytest
from app.domain.corte.capitulos import (
    Capitulo,
    capitulos_da_descricao,
    capitulos_no_video,
    prender_a_live,
    problemas_da_lista,
    trocar_capitulos,
)

_TEXTO = (
    "Um corpo com  dois espaços.\nDebate às 20:00 na live.\n\n"
    "Capítulos:\n00:00 Abertura\n01:20 O nó\n03:05 Fim\n\n👉 Live: https://x/y?t=10\n\n#tag "
)


def _lista(*inicios):
    return [Capitulo(inicio, f"T{i}") for i, inicio in enumerate(inicios)]


def test_acha_so_as_linhas_de_capitulo():
    assert capitulos_da_descricao(_TEXTO) == [
        Capitulo(0, "Abertura"),
        Capitulo(80, "O nó"),
        Capitulo(185, "Fim"),
    ]


@pytest.mark.parametrize(
    "texto",
    ["", "Debate às 20:00", "20:00 começa o debate\nE segue o texto", "Placar 3:0 e 2:1"],
)
def test_horario_no_texto_nao_e_capitulo(texto):
    assert capitulos_da_descricao(texto) == []
    assert trocar_capitulos(texto, _lista(0, 60, 120)) == texto


def test_le_o_tempo_como_o_youtube_o_aceita():
    texto = "0:00 A\n1:05 B\n1:02:03 C"
    assert [c.inicio_seg for c in capitulos_da_descricao(texto)] == [0, 65, 3723]


def test_reescreve_so_as_linhas_e_o_resto_fica_byte_a_byte():
    novo = trocar_capitulos(_TEXTO, [Capitulo(0, "Abertura"), Capitulo(60, "O nó")])
    assert novo == _TEXTO.replace("01:20 O nó\n03:05 Fim", "01:00 O nó")


def test_a_quebra_de_linha_do_windows_fica():
    texto = "Oi\r\n\r\n00:00 A\r\n01:00 B\r\n02:00 C\r\nfim"
    novo = trocar_capitulos(texto, [Capitulo(0, "A"), Capitulo(50, "B"), Capitulo(110, "C")])
    assert novo == "Oi\r\n\r\n00:00 A\r\n00:50 B\r\n01:50 C\r\nfim"


@pytest.mark.parametrize(
    ("inicios", "duracao", "trecho_do_aviso"),
    [
        ((0, 60), 600, "3"),
        ((10, 60, 120), 600, "00:00"),
        ((0, 300, 120), 600, "ordem"),
        ((0, 60, 60), 600, "ordem"),
        ((0, 3, 60), 600, "10 segundos"),
        ((0, 60, 595), 600, "10 segundos"),
        ((0, 60, 700), 600, "fim do vídeo"),
    ],
)
def test_diz_por_que_o_youtube_recusaria(inicios, duracao, trecho_do_aviso):
    assert trecho_do_aviso in " ".join(problemas_da_lista(_lista(*inicios), duracao))


@pytest.mark.parametrize("duracao", [600, None])
def test_lista_boa_nao_tem_problema(duracao):
    assert problemas_da_lista(_lista(0, 60, 120), duracao) == []


def test_descricao_sem_capitulo_nao_e_problema():
    assert problemas_da_lista([], 600) == []


# ── O tempo ─────────────────────────────────────────────────────────────────


def test_o_capitulo_que_saiu_volta_mesmo_com_o_vizinho_esticado():
    abc = [Capitulo(0, "A"), Capitulo(30, "B"), Capitulo(80, "C")]
    presos = prender_a_live(abc, [(0, 100)])
    sem_b = [(0, 30), (80, 100)]
    assert capitulos_no_video(presos, sem_b) == [Capitulo(0, "A"), Capitulo(30, "C")]
    # O operador adianta o C em 5 s enquanto o B está fora.
    presos = prender_a_live([Capitulo(0, "A"), Capitulo(25, "C")], sem_b, presos)
    titulos = [c.titulo for c in capitulos_no_video(presos, [(0, 100)])]
    assert titulos == ["A", "C", "B", "C"]


def test_trecho_que_nenhum_capitulo_cobre_segue_no_que_toca():
    presos = prender_a_live([Capitulo(0, "A"), Capitulo(20, "B")], [(20, 40), (60, 80)])
    # Entraram 20 s antes de tudo e 20 s entre os dois.
    assert capitulos_no_video(presos, [(0, 80)]) == [Capitulo(0, "A"), Capitulo(60, "B")]


def test_sobra_de_menos_de_um_segundo_nao_vira_capitulo():
    presos = prender_a_live(_lista(0, 30, 60), [(0, 100)])
    assert capitulos_no_video(presos, [(0, 30.4), (60, 100)]) == [
        Capitulo(0, "T0"),
        Capitulo(30, "T2"),
    ]


def test_lista_com_linhas_em_branco_entre_os_capitulos():
    texto = "00:00 A\n\n01:00 B\n\n02:00 C\n\nfim"
    novo = trocar_capitulos(texto, [Capitulo(0, "A"), Capitulo(50, "B")])
    assert novo == "00:00 A\n\n00:50 B\n\nfim"


# ── O cabeçalho "Capítulos:" ────────────────────────────────────────────────


@pytest.mark.parametrize("cabecalho", ["Capítulos:", "CAPITULOS", "## 📌 Capítulos"])
def test_lista_sob_o_cabecalho_que_nao_comeca_em_zero_avisa(cabecalho):
    lista = capitulos_da_descricao(f"Texto\n\n{cabecalho}\n00:05 A\n00:40 B\n01:20 C")
    assert problemas_da_lista(lista, 200) == ["o primeiro precisa começar em 00:00"]


def test_frase_que_cita_capitulos_nao_e_cabecalho():
    assert capitulos_da_descricao("Capítulos do livro\n20:00 Debate") == []
