"""RN-75 dentro da RN-61: quando a cadeia ainda deve o mapa de assuntos."""

from app.domain.projeto.cadeia_da_analise import (
    ASSUNTOS,
    INTERROMPIDA,
    TRECHOS,
    Cadeia,
    gravar,
    ler,
    pedir_de_novo,
)


def _so_falta_o_mapa() -> Cadeia:
    return Cadeia(faltam=[], falta_trechos=False, faltam_assuntos=True)


def test_a_cadeia_gravada_antes_do_mapa_nao_o_pede():
    antiga = ler('{"faltam": [], "falta_trechos": false, "falhas": {}}')
    assert not antiga.aberta
    assert antiga.situacao_dos_assuntos(rodando=False) is None


def test_o_pedido_do_mapa_sobrevive_a_gravacao():
    cadeia = _so_falta_o_mapa()
    cadeia.falhar(ASSUNTOS, "sem login")
    assert ler(gravar(cadeia)) == cadeia


def test_a_cadeia_so_fecha_com_o_mapa():
    cadeia = _so_falta_o_mapa()
    assert cadeia.aberta
    cadeia.concluir_assuntos()
    assert not cadeia.aberta


def test_mapa_que_falhou_espera_o_repetir_e_nao_pede_as_ias():
    cadeia = _so_falta_o_mapa()
    cadeia.falhar(ASSUNTOS, "sem login")
    assert not cadeia.aberta
    assert cadeia.incompleta
    cadeia.repetir()
    assert cadeia.vai_separar_assuntos
    assert cadeia.a_analisar == []


def test_mapa_que_o_operador_mandou_parar_nao_deixa_a_analise_incompleta():
    cadeia = _so_falta_o_mapa()
    cadeia.falhar(ASSUNTOS, INTERROMPIDA)
    assert not cadeia.incompleta
    cadeia.falhar(TRECHOS, INTERROMPIDA)
    assert cadeia.incompleta


def test_pedir_as_duas_de_novo_so_leva_o_mapa_que_ainda_falta():
    assert pedir_de_novo(_so_falta_o_mapa()).faltam_assuntos
    assert not pedir_de_novo(Cadeia()).faltam_assuntos
    assert not pedir_de_novo(None).faltam_assuntos
