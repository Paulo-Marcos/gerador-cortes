"""RN-33: o rótulo provisório é um só, para o corte e para o short."""

import pytest
from app.domain.compartilhado.titulo_provisorio import cita_o_rotulo, e_provisorio
from app.domain.corte.metadado_corte import titulo_de_publicacao


@pytest.mark.parametrize(
    "rotulo",
    [
        "Corte manual #3",
        "Corte manual #2 (2) (2)",
        "Trecho manual #3",
        "[Desvio #4] Trecho manual",
        "[Desvio #4] Trecho manual (2)",
        # O trecho removido sem motivo escrito.
        "[Desvio #4]",
        "[Desvio #4] ",
    ],
)
def test_todo_rotulo_e_provisorio_no_corte_e_no_short(rotulo):
    assert e_provisorio(rotulo)
    assert titulo_de_publicacao(f"🔥 {rotulo}", rotulo) == ""
    assert titulo_de_publicacao("O gerado", rotulo) == "O gerado"


@pytest.mark.parametrize(
    "titulo",
    [
        # O motivo é da IA ou do operador: diz do que o trecho trata.
        "[Desvio #4] A tangente sobre juros",
        "[Desvio #4] Trecho manual sobre juros",
        "Trecho manual do carro",
        "Corte manual",
        "",
    ],
)
def test_motivo_de_verdade_e_titulo_digitado_nao_sao_provisorios(titulo):
    assert not e_provisorio(titulo)


def test_o_rotulo_da_leitura_tambem_nao_se_publica():
    """Marcar como Leitura prefixa o que estiver no metadado, inclusive o rótulo copiado."""
    copiado = "Leitura - Hegel - PT.1 | Corte manual #3"
    assert titulo_de_publicacao(copiado, "Corte manual #3") == ""


def test_prompt_que_cita_o_rotulo():
    assert cita_o_rotulo('headline "CORTE MANUAL #3"')
    assert cita_o_rotulo('headline "Trecho manual"')
    # Sem número é só português: "corte manual" pode ser o assunto.
    assert not cita_o_rotulo("a barber giving a corte manual")
