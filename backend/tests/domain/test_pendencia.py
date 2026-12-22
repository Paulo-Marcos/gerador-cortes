"""RN-54: quando a pendência vence, e de onde a conta parte (#579)."""

from datetime import datetime, timedelta

import pytest
from app.domain.publicacao.pendencia import (
    ESTADOS_PENDENTES,
    PRAZO_EM_DIAS,
    idade_em_dias,
    situacao_da_pendencia,
)
from app.domain.publicacao.ritmo_publicacao import EstadoItem

AGORA = datetime(2026, 12, 22, 12, 0)


def _ha(dias: float) -> datetime:
    return AGORA - timedelta(days=dias)


def test_o_prazo_e_de_14_dias():
    assert PRAZO_EM_DIAS == 14


@pytest.mark.parametrize(
    ("dias", "situacao"),
    [(0, "viva"), (13, "viva"), (14, "viva"), (14.99, "viva"), (15, "vencida"), (40, "vencida")],
)
def test_vence_no_dia_seguinte_ao_limite(dias, situacao):
    assert situacao_da_pendencia(criado_em=_ha(dias), agora=AGORA) == situacao


@pytest.mark.parametrize("campo", ["agendado_para", "retomada_em"])
@pytest.mark.parametrize(("dias", "situacao"), [(-3, "viva"), (14, "viva"), (15, "vencida")])
def test_a_conta_parte_da_data_marcada_ou_da_retomada(campo, dias, situacao):
    datas = {campo: _ha(dias)}
    assert situacao_da_pendencia(criado_em=_ha(40), agora=AGORA, **datas) == situacao


def test_data_marcada_antiga_nao_adianta_o_vencimento():
    situacao = situacao_da_pendencia(criado_em=_ha(2), agendado_para=_ha(30), agora=AGORA)
    assert situacao == "viva"


@pytest.mark.parametrize("dias", [1, 40])
def test_dispensada_fica_dispensada_nova_ou_velha(dias):
    situacao = situacao_da_pendencia(criado_em=_ha(dias), dispensada_em=_ha(0), agora=AGORA)
    assert situacao == "dispensada"


def test_a_idade_conta_dias_completos():
    assert [idade_em_dias(_ha(d), AGORA) for d in (0, 0.99, 1, 13.5, 32)] == [0, 0, 1, 13, 32]


def test_so_o_que_ainda_pede_um_gesto_e_pendencia():
    assert ESTADOS_PENDENTES == {
        EstadoItem.AGUARDANDO,
        EstadoItem.PREPARANDO,
        EstadoItem.SUA_VEZ,
        EstadoItem.CONFERIR,
    }
