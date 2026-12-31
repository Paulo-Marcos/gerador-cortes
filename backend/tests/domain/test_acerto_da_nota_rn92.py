"""RN-92: a marca do operador vence; sem ela, o que ele fez no corte responde."""

import pytest
from app.domain.corte.acerto_da_nota import indice_de_acerto, julgar, mexeu_no_ponto

# A emenda toca aos 30 s do bruto.
DA_NOTA = [(100.0, 130.0), (150.0, 200.0)]
MEXIDO = [(100.0, 128.0), (150.0, 200.0)]


def _julgar(gravidade="grave", marca=None, agora=DA_NOTA, pode_deduzir=True, momento="00:30"):
    marcas = {"0": marca} if marca else {}
    motivo = {"momento": momento, "gravidade": gravidade}
    [julgado] = julgar([motivo], marcas, DA_NOTA, agora, pode_deduzir=pode_deduzir)
    return julgado["julgamento"], julgado["julgado_por"]


@pytest.mark.parametrize("gravidade", ["media", "grave"])
def test_de_media_para_pior_o_que_ele_fez_no_ponto_responde(gravidade):
    assert _julgar(gravidade) == ("nao_acertou", "app")
    assert _julgar(gravidade, agora=MEXIDO) == ("acertou", "app")


def test_leve_so_conta_com_a_marca():
    assert _julgar("leve") == (None, None)
    assert _julgar("leve", agora=MEXIDO) == (None, None)
    assert _julgar("leve", marca="acertou") == ("acertou", "operador")


def test_a_marca_vence_a_deducao_e_nao_espera_a_aprovacao():
    assert _julgar(marca="acertou") == ("acertou", "operador")
    assert _julgar(marca="nao_acertou", agora=MEXIDO) == ("nao_acertou", "operador")
    assert _julgar(marca="nao_acertou", pode_deduzir=False) == ("nao_acertou", "operador")


def test_sem_poder_deduzir_fica_sem_resposta():
    assert _julgar(agora=MEXIDO, pode_deduzir=False) == (None, None)


def test_motivo_sem_ponto_fica_sem_resposta():
    assert _julgar(momento="+00:05") == (None, None)
    assert _julgar(momento="09:00") == (None, None)


@pytest.mark.parametrize(
    ("agora", "mexeu"),
    [
        ([(100.0, 130.0), (150.0, 200.0)], False),
        # Longe do ponto: no começo do corte, e mais adiante.
        ([(110.0, 130.0), (150.0, 200.0)], False),
        ([(100.0, 130.0), (150.0, 170.0), (180.0, 200.0)], False),
        # Na vizinhança: aparou um lado, devolveu parte do que saiu, tirou a frase de depois.
        ([(100.0, 128.0), (150.0, 200.0)], True),
        ([(100.0, 135.0), (150.0, 200.0)], True),
        ([(100.0, 130.0), (150.0, 152.0), (160.0, 200.0)], True),
        # O próprio ponto saiu, e o bloco trocou de lugar.
        ([(100.0, 130.0), (160.0, 200.0)], True),
        ([(150.0, 200.0), (100.0, 130.0)], True),
    ],
)
def test_mexer_no_ponto_e_mudar_o_que_toca_em_volta_dele(agora, mexeu):
    assert mexeu_no_ponto("00:30", DA_NOTA, agora) is mexeu


def test_nota_sem_os_trechos_nao_diz_se_mexeu():
    assert mexeu_no_ponto("00:30", [], DA_NOTA) is None


def _motivos(ia, tipo, acertos, erros, por="app"):
    return [
        (ia, {"tipo": tipo, "julgamento": j, "julgado_por": por})
        for j in ["acertou"] * acertos + ["nao_acertou"] * erros
    ]


def test_o_indice_separa_por_ia_e_por_tipo_e_poucos_casos_nao_viram_porcentagem():
    motivos = (
        _motivos("gemini", "repeticao", 1, 2, por="operador")
        + _motivos("claude", "fecho_fraco", 1, 0)
        + _motivos("claude", "repeticao", 6, 4)
        + [("claude", {"tipo": "repeticao", "julgamento": None, "julgado_por": None})]
    )
    claude, gemini = indice_de_acerto(motivos)
    assert (claude["ia"], claude["casos"], claude["acertos"], claude["porcentagem"]) == (
        "claude", 11, 7, 64,
    )  # fmt: skip
    assert [(t["tipo"], t["casos"], t["porcentagem"]) for t in claude["tipos"]] == [
        ("repeticao", 10, 60),
        ("fecho_fraco", 1, None),
    ]
    assert (gemini["casos"], gemini["marcados"], gemini["porcentagem"]) == (3, 3, None)
