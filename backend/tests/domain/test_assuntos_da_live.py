"""RN-75, a regra pura: de onde a onde vai cada assunto da live."""

import pytest
from app.domain.compartilhado.erros import ServicoExternoFalhou
from app.domain.projeto.assuntos_da_live import (
    TITULO_SEM_FALA,
    Comeco,
    agrupar_em_blocos,
    ler_resposta,
    montar_o_mapa,
    repartir,
)

DURACAO = 1800


def _falas(*intervalos: tuple[int, int], texto: str = "a conversa segue") -> list[dict]:
    """Uma fala a cada 5 s dentro de cada intervalo."""
    return [
        {"start": float(s), "end": s + 5.0, "texto": texto}
        for inicio, fim in intervalos
        for s in range(inicio, fim, 5)
    ]


def _blocos(*intervalos):
    return agrupar_em_blocos(_falas(*(intervalos or [(0, DURACAO)])))


def _bloco_em(blocos, seg: float) -> int:
    return next(b.numero for b in blocos if b.inicio_seg >= seg)


def _comeco(blocos, seg: float, titulo: str) -> Comeco:
    return Comeco(_bloco_em(blocos, seg), titulo, "", "")


def _resumido(mapa) -> list[tuple[str, float, float]]:
    return [(a.titulo, a.inicio_seg, a.fim_seg) for a in mapa]


def _resposta(blocos, *assuntos: dict, **outros) -> dict:
    return {"assuntos": list(assuntos), "ultimo_bloco": blocos[-1].numero, **outros}


# ─── os blocos ────────────────────────────────────────────────────────────────


def test_a_fala_vira_blocos_numerados_com_o_tempo_da_live():
    blocos = _blocos((0, 60))
    assert [(b.numero, b.inicio_seg, b.fim_seg) for b in blocos] == [
        (0, 0, 25),
        (1, 25, 50),
        (2, 50, 60),
    ]
    assert blocos[1].linha.startswith("[1] (")
    assert "00:25" in blocos[1].linha


def test_marca_de_som_nao_e_fala():
    musica = _falas((0, 300), texto="[Música]")
    assert agrupar_em_blocos(musica) == []
    assert agrupar_em_blocos([*musica, *_falas((300, 330))])[0].inicio_seg == 300


def test_marca_de_som_no_meio_da_frase_nao_apaga_a_fala():
    (bloco,) = agrupar_em_blocos(_falas((0, 5), texto="[risos] e por isso votei"))
    assert "por isso votei" in bloco.texto


# ─── o mapa ───────────────────────────────────────────────────────────────────


def test_o_fim_de_um_assunto_e_o_comeco_do_proximo_e_a_live_fica_coberta():
    blocos = _blocos()
    mapa = montar_o_mapa(
        [_comeco(blocos, 0, "Abertura"), _comeco(blocos, 600, "Conta de luz")], blocos, DURACAO
    )
    assert _resumido(mapa) == [("Abertura", 0, 600), ("Conta de luz", 600, DURACAO)]


def test_intervalo_longo_sem_fala_tem_nome_neutro_dado_pelo_codigo():
    blocos = _blocos((200, 900), (1200, 1500))
    mapa = montar_o_mapa([_comeco(blocos, 0, "Conta de luz")], blocos, DURACAO)
    assert _resumido(mapa) == [
        (TITULO_SEM_FALA, 0, 200),
        ("Conta de luz", 200, 900),
        (TITULO_SEM_FALA, 900, 1200),
        ("Conta de luz", 1200, 1500),
        (TITULO_SEM_FALA, 1500, DURACAO),
    ]
    assert [a.sem_fala for a in mapa] == [True, False, True, False, True]


def test_pausa_curta_e_do_assunto_em_curso():
    blocos = _blocos((60, 900), (1000, DURACAO))
    mapa = montar_o_mapa([_comeco(blocos, 0, "Conta de luz")], blocos, DURACAO)
    assert _resumido(mapa) == [("Conta de luz", 0, DURACAO)]


def test_comentario_de_passagem_vira_parte_do_vizinho():
    blocos = _blocos()
    comecos = [
        _comeco(blocos, 0, "Oi"),
        _comeco(blocos, 50, "Conta de luz"),
        _comeco(blocos, 900, "Um aparte"),
        _comeco(blocos, 950, "Escola"),
    ]
    assert _resumido(montar_o_mapa(comecos, blocos, DURACAO)) == [
        ("Conta de luz", 0, 950),
        ("Escola", 950, DURACAO),
    ]


def test_transcricao_que_passa_da_duracao_gravada_nao_perde_o_final():
    blocos = _blocos()
    (assunto,) = montar_o_mapa([_comeco(blocos, 0, "Tudo")], blocos, 0)
    assert assunto.fim_seg == DURACAO


# ─── a resposta da IA ─────────────────────────────────────────────────────────


def test_le_os_comecos_em_ordem_e_o_primeiro_abre_a_live():
    blocos = _blocos()
    resposta = _resposta(
        blocos,
        {"bloco": 30, "titulo": "Escola", "resumo": "O que mudou.", "tema_sugerido": "Educação"},
        {"bloco": "2", "titulo": "  Conta \n de luz "},
    )
    assert ler_resposta(resposta, blocos, ha_anterior=False) == [
        Comeco(0, "Conta de luz", "", ""),
        Comeco(30, "Escola", "O que mudou.", "Educação"),
    ]


@pytest.mark.parametrize(
    "mudanca",
    [
        {"assuntos": []},
        {"assuntos": None},
        {"assuntos": ["Escola"]},
        {"assuntos": [{"bloco": 0, "titulo": "  "}]},
        {"assuntos": [{"titulo": "Escola"}]},
        {"assuntos": [{"bloco": True, "titulo": "Escola"}]},
        {"assuntos": [{"bloco": 9999, "titulo": "Escola"}]},
        {"assuntos": [{"bloco": -1, "titulo": "Escola"}]},
        {"ultimo_bloco": 3},
        {"ultimo_bloco": None},
    ],
)
def test_resposta_que_nao_serve_e_recusada_inteira(mudanca):
    blocos = _blocos()
    certa = _resposta(blocos, {"bloco": 0, "titulo": "Escola"})
    with pytest.raises(ServicoExternoFalhou):
        ler_resposta({**certa, **mudanca}, blocos, ha_anterior=False)


def test_titulo_comprido_e_cortado_com_reticencias():
    blocos = _blocos()
    (comeco,) = ler_resposta(
        _resposta(blocos, {"bloco": 0, "titulo": "palavra " * 30}), blocos, ha_anterior=False
    )
    assert len(comeco.titulo) <= 80
    assert comeco.titulo.endswith("…")


# ─── a live que não cabe numa chamada ─────────────────────────────────────────


def test_a_live_comum_vai_numa_parte_so_e_a_enorme_se_divide_sem_perder_bloco():
    blocos = _blocos()
    assert repartir(blocos, 1_000_000) == [blocos]
    partes = repartir(blocos, 2_000)
    assert len(partes) > 1
    assert [b for parte in partes for b in parte] == blocos
    assert all(sum(len(b.linha) + 1 for b in parte) <= 2_000 for parte in partes)


def test_a_ia_diz_que_a_parte_continua_o_assunto_anterior_e_nada_se_parte_ali():
    segunda = _blocos()[36:]
    repetido = {"bloco": segunda[0].numero, "titulo": "Outro nome para o mesmo"}
    novo = {"bloco": 50, "titulo": "Escola"}
    resposta = _resposta(segunda, repetido, novo, continua_o_anterior=True)
    assert [c.titulo for c in ler_resposta(resposta, segunda, ha_anterior=True)] == ["Escola"]


def test_a_parte_inteira_no_assunto_anterior_nao_traz_comeco_nenhum():
    segunda = _blocos()[36:]
    resposta = _resposta(segunda, continua_o_anterior=True)
    assert ler_resposta(resposta, segunda, ha_anterior=True) == []


def test_na_primeira_parte_nao_ha_o_que_continuar():
    blocos = _blocos()
    with pytest.raises(ServicoExternoFalhou):
        ler_resposta(_resposta(blocos, continua_o_anterior=True), blocos, ha_anterior=False)
