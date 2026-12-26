"""Ler os capítulos custa o tamanho do texto, também com milhares de espaços na linha (RN-74)."""

from time import perf_counter

import pytest
from app.domain.corte.capitulos import Capitulo, capitulos_da_descricao, trocar_capitulos

_MUITOS = 60_000


@pytest.mark.parametrize("espaco", [" ", "\t"], ids=["espaço", "tab"])
@pytest.mark.parametrize(
    "linha",
    ["00:00 a{}b", "00:00{}a", "{}00:00 a", "00:00 a{}", "{}capítulos{}:x"],
    ids=["no título", "depois do tempo", "antes do tempo", "no fim", "no cabeçalho"],
)
def test_linha_com_milhares_de_espacos_se_le_na_hora(linha, espaco):
    texto = linha.replace("{}", espaco * _MUITOS)
    comeco = perf_counter()
    capitulos_da_descricao(texto)
    # Com custo quadrático, "no título" leva vários segundos; na hora são milésimos.
    assert perf_counter() - comeco < 1


def test_o_titulo_fica_como_estava():
    texto = "00:00  A  de  dentro \t \n00:30\tB\t\r\n01:00 C"
    esperado = [Capitulo(0, "A  de  dentro"), Capitulo(30, "B"), Capitulo(60, "C")]
    assert capitulos_da_descricao(texto) == esperado
    assert trocar_capitulos(texto, esperado) == texto
