"""RN-56: todo bruto tem um parecer, e só a medição do próprio bruto diz "no tempo"."""

from dataclasses import replace

import pytest
from app.domain.projeto.parecer_da_sincronia import (
    Base,
    Motivo,
    RegistroDoBruto,
    concluir_a_base,
    explicar_a_falta_de_sinal,
    obter_o_maior_atraso,
)

COMUM = RegistroDoBruto(
    a_mao=False,
    a_mao_mudou_depois=False,
    webcam_ms=[],
    webcam_corrigida=False,
    tem_registro=True,
    montado=False,
)


def _webcam(live_ms=0, degraus=(), *, conclusiva=True, normal_ms=0):
    return {
        "conclusiva": conclusiva,
        "atraso_normal_ms": normal_ms,
        "atraso_da_live_ms": live_ms,
        "degraus": [{"inicio_seg": i, "fim_seg": f, "atraso_ms": ms} for i, f, ms in degraus],
    }


def _concluir(registro=COMUM, webcam=None, medido_ms=0, corrige_ms=0):
    return concluir_a_base(registro, webcam, medido_ms=medido_ms, corrige_ms=corrige_ms)


@pytest.mark.parametrize(
    ("registro", "base"),
    [
        ({"a_mao": True, "a_mao_mudou_depois": True}, Base.A_MAO_PENDENTE),
        ({"webcam_corrigida": True, "a_mao": True}, Base.CORRIGIDO),
        ({"a_mao": True, "montado": True}, Base.A_MAO),
        ({"montado": True}, Base.MONTADO),
        ({"tem_registro": False}, Base.ANTIGO),
    ],
)
def test_o_que_o_bruto_traz_vem_antes_da_medida_da_live(registro, base):
    achada = _concluir(replace(COMUM, **registro), _webcam(700), medido_ms=700, corrige_ms=700)
    assert achada is base


@pytest.mark.parametrize(
    ("webcam", "medido_ms", "corrige_ms", "base"),
    [
        (_webcam(700), 700, 700, Base.SEM_A_CORRECAO),
        (_webcam(250), 250, 0, Base.NAO_MEXEU),
        (_webcam(), 0, 0, Base.SEM_ATRASO),
        (None, 0, 0, Base.SEM_MEDIDA),
        (_webcam(conclusiva=False), 0, 0, Base.SEM_SINAL),
        # Um nível alto que não se sustentou na live não é atraso nem é "tudo certo".
        (_webcam(normal_ms=700), 0, 0, Base.SEM_SINAL),
        # A medida antiga que desconfia da live inteira vai ser refeita: não vale como resposta.
        (
            {"conclusiva": True, "atraso_normal_ms": 700, "degraus": []},
            0,
            0,
            Base.SEM_MEDIDA,
        ),
    ],
)
def test_sem_nada_corrigido_vale_o_que_a_live_mediu(webcam, medido_ms, corrige_ms, base):
    assert _concluir(webcam=webcam, medido_ms=medido_ms, corrige_ms=corrige_ms) is base


def test_o_atraso_deste_bruto_e_o_dos_trechos_dele():
    degrau = (100.0, 200.0, 400)
    assert obter_o_maior_atraso(_webcam(0, [degrau]), [(0.0, 50.0)]) == 0
    assert obter_o_maior_atraso(_webcam(0, [degrau]), [(0.0, 50.0), (120.0, 140.0)]) == 400
    # A virada no meio do trecho: só um lado está fora, e é ele que conta.
    assert obter_o_maior_atraso(_webcam(0, [degrau]), [(0.0, 110.0)]) == 400
    # O degrau que desfaz o atraso da live deixa o trecho no lugar.
    assert obter_o_maior_atraso(_webcam(-400, [degrau]), [(120.0, 140.0)]) == 0
    assert obter_o_maior_atraso(_webcam(250), [(0.0, 50.0)]) == 250
    assert obter_o_maior_atraso(_webcam(250, conclusiva=False), [(0.0, 50.0)]) == 0
    assert obter_o_maior_atraso(None, [(0.0, 50.0)]) == 0


@pytest.mark.parametrize(
    ("com_rosto", "medidas", "conclusiva", "motivo"),
    [
        (0, 160, False, Motivo.POUCO_ROSTO),
        (39, 160, False, Motivo.POUCO_ROSTO),
        (40, 160, False, Motivo.SEM_PAR),
        # Um bloco da medida precisa de 12 janelas com rosto, seja qual for a proporção.
        (11, 20, False, Motivo.POUCO_ROSTO),
        (11, 11, False, Motivo.LIVE_CURTA),
        (100, 160, True, Motivo.INSTAVEL),
    ],
)
def test_o_motivo_da_falta_de_sinal_sai_dos_numeros_da_medida(
    com_rosto, medidas, conclusiva, motivo
):
    webcam = _webcam(conclusiva=conclusiva) | {
        "janelas_com_rosto": com_rosto,
        "janelas_medidas": medidas,
    }
    assert explicar_a_falta_de_sinal(webcam) is motivo
