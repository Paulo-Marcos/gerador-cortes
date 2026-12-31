"""RN-92: onde começa e onde acaba o "naquele ponto", inclusive na ponta final do bruto."""

import pytest
from app.domain.corte.acerto_da_nota import mexeu_no_ponto

# A emenda toca aos 30 s do bruto: 130 s da live de um lado, 150 s do outro.
DA_NOTA = [(100.0, 130.0), (150.0, 200.0)]


@pytest.mark.parametrize(
    ("agora", "mexeu"),
    [
        ([(100.0, 126.0), (126.5, 130.0), (150.0, 200.0)], True),
        ([(100.0, 123.5), (124.0, 130.0), (150.0, 200.0)], False),
        ([(100.0, 130.0), (150.0, 154.0), (154.5, 200.0)], True),
        ([(100.0, 130.0), (150.0, 156.0), (156.5, 200.0)], False),
    ],
    ids=["4 s antes", "6 s antes", "4 s depois", "6 s depois"],
)
def test_a_vizinhanca_sao_cinco_segundos_de_cada_lado(agora, mexeu):
    assert mexeu_no_ponto("00:30", DA_NOTA, agora) is mexeu


@pytest.mark.parametrize("fim", [179.0, 179.5, 179.8, 179.98, 180.0])
def test_o_tempo_arredondado_alem_do_fim_nao_conta_como_mexer(fim):
    da_nota = [(100.0, fim)]
    assert mexeu_no_ponto("01:20", da_nota, da_nota) is False
    assert mexeu_no_ponto("01:20", da_nota, [(100.0, 177.0)]) is True
    assert mexeu_no_ponto("01:20", da_nota, [(100.0, 185.0)]) is True
