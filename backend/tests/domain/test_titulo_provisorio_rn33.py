"""RN-33: o rótulo provisório é um só, para o corte e para o short."""

import pytest
from app.domain.compartilhado.titulo_provisorio import (
    cita_o_rotulo,
    e_provisorio,
    resumo_de_verdade,
)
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
        # Dividir um corte sem título nenhum.
        "Corte #3 (2)",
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
        "Corte #3",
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


def test_a_manchete_tirada_do_titulo_de_verdade_nao_e_o_rotulo():
    manchete = 'headline "TRECHO MANUAL DO CARRO"'
    assert not cita_o_rotulo(manchete, "[Desvio #4] Trecho manual do carro")
    assert cita_o_rotulo(manchete, "A conta dos juros")
    # O nome provisório não é título, e o número só existe no rótulo.
    assert cita_o_rotulo('headline "TRECHO MANUAL"', "[Desvio #4] Trecho manual")
    assert cita_o_rotulo('headline "TRECHO MANUAL #3"', "Trecho manual do carro")


_AUTOMATICO = "Criado a partir do desvio do Corte #3: "


@pytest.mark.parametrize(
    ("gravado", "lido"),
    [
        (f"{_AUTOMATICO}Trecho manual", ""),
        (_AUTOMATICO, ""),
        (f"{_AUTOMATICO}A tangente sobre juros", f"{_AUTOMATICO}A tangente sobre juros"),
        # Mesclar cortes emenda os dois resumos.
        (f"Fala dos juros.\n\n{_AUTOMATICO}Trecho manual", "Fala dos juros."),
        (f"{_AUTOMATICO}Trecho manual\n\nFala dos juros.", "Fala dos juros."),
        ("Um trecho manual do carro.", "Um trecho manual do carro."),
        ("", ""),
        (None, ""),
    ],
)
def test_o_resumo_automatico_sem_motivo_conta_como_vazio(gravado, lido):
    assert resumo_de_verdade(gravado) == lido
