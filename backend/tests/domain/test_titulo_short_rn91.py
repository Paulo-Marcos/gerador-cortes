"""RN-91: o nome provisório do trecho manual serve para achar o short, nunca para publicar."""

import pytest
from app.domain.short.titulo_short import (
    cita_o_rotulo,
    e_provisorio,
    nome_depois_do_post,
    rotulo_de_trecho_manual,
    titulo_de_verdade,
)


@pytest.mark.parametrize(
    "provisorio",
    [
        rotulo_de_trecho_manual(3),
        "Trecho manual #12",  # o que já está gravado nos shorts antigos
        "Trecho manual",
        "  trecho manual #2  ",
        "[Desvio #4] Trecho manual",  # o corte criado de um trecho removido
    ],
)
def test_o_rotulo_provisorio_nao_e_titulo(provisorio):
    assert e_provisorio(provisorio)
    assert titulo_de_verdade(provisorio) == ""


@pytest.mark.parametrize("titulo", ["O erro dos juros", "Trecho manual de instruções da Selic"])
def test_o_titulo_escrito_vale(titulo):
    assert not e_provisorio(titulo)
    assert titulo_de_verdade(f"  {titulo} ") == titulo


def test_vazio_nao_e_provisorio():
    """Vazio é outra coisa: quem lê cai no título do corte, como sempre fez."""
    assert not e_provisorio("")
    assert not e_provisorio(None)
    assert titulo_de_verdade(None) == ""


def test_o_post_da_nome_ao_short_provisorio():
    assert nome_depois_do_post("Trecho manual #1", "A conta não fecha") == "A conta não fecha"


def test_o_nome_que_o_operador_digitou_fica():
    assert nome_depois_do_post("O erro dos juros", "A conta não fecha") == "O erro dos juros"


def test_sem_titulo_no_post_o_nome_nao_muda():
    assert nome_depois_do_post("Trecho manual #1", "") == "Trecho manual #1"
    assert nome_depois_do_post("Trecho manual #1", "Trecho manual #1") == "Trecho manual #1"


def test_acha_o_rotulo_no_meio_de_um_prompt():
    assert cita_o_rotulo('headline "TRECHO MANUAL #3" in bright yellow')
    assert not cita_o_rotulo('headline "A CONTA NÃO FECHA" in bright yellow')
