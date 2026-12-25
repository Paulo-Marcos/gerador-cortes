"""RN-61, a regra pura: o que falta rodar e quais cortes pedem trechos."""

import pytest
from app.domain.projeto.cadeia_da_analise import (
    Cadeia,
    CorteDaCadeia,
    gravar,
    ler,
    pedir_de_novo,
    retomar,
)


def _corte(id: str = "c", modelos=("claude",), inicio=10.0, fim=50.0, geracoes=0) -> CorteDaCadeia:
    return CorteDaCadeia(id, modelos, inicio, fim, geracoes)


def test_a_live_que_nunca_pediu_nao_tem_cadeia():
    assert ler(None) is None
    assert ler("") is None


def test_o_que_se_grava_e_o_que_se_le():
    cadeia = Cadeia(usar_diarizacao=False)
    cadeia.comecar([_corte("antigo", geracoes=2)])
    cadeia.concluir("claude")
    cadeia.falhar("gemini", "sem login")
    assert ler(gravar(cadeia)) == cadeia


def test_quem_falhou_espera_o_operador_e_repetir_libera_so_ela():
    cadeia = Cadeia()
    cadeia.concluir("claude")
    cadeia.falhar("gemini", "sem login")
    assert cadeia.a_analisar == []
    cadeia.repetir()
    assert cadeia.a_analisar == ["gemini"]


def test_a_cadeia_fecha_quando_nada_mais_roda_sozinho():
    cadeia = Cadeia()
    assert cadeia.aberta
    cadeia.concluir("claude")
    cadeia.falhar("gemini", "x")
    assert cadeia.aberta, "faltam os trechos"
    cadeia.falhar("trechos", "x")
    assert not cadeia.aberta


@pytest.mark.parametrize(
    ("corte", "pede"),
    [
        (_corte("novo"), True),
        (_corte("novo", geracoes=1), False),
        (_corte("novo", modelos=("manual",)), False),
        (_corte("antigo"), False),
        (_corte("antigo", fim=90.0), True),
        (_corte("antigo", fim=90.0, geracoes=1), False),
    ],
    ids=["novo", "ja-gerado", "feito-a-mao", "de-antes", "alargado", "alargado-e-gerado"],
)
def test_quais_cortes_pedem_trechos(corte, pede):
    cadeia = Cadeia()
    cadeia.comecar([_corte("antigo")])
    assert cadeia.pede_trechos(corte) is pede


def test_a_retomada_nao_refaz_a_foto_dos_cortes_de_antes():
    cadeia = Cadeia()
    cadeia.comecar([])
    cadeia.comecar([_corte("nasceu-na-cadeia")])
    assert cadeia.pede_trechos(_corte("nasceu-na-cadeia"))


def test_o_corte_das_duas_vai_para_a_ia_que_nao_falhou():
    cadeia = Cadeia()
    corte = _corte(modelos=("claude", "gemini"))
    assert cadeia.ia_dos_trechos(corte) == "claude"
    cadeia.falhar("claude", "x")
    assert cadeia.ia_dos_trechos(corte) == "gemini"


def test_o_motivo_igual_nas_duas_aparece_uma_vez():
    cadeia = Cadeia()
    cadeia.falhar("claude", "sem fala")
    cadeia.falhar("gemini", "sem fala")
    assert cadeia.motivo_das_falhas() == "sem fala"
    cadeia.falhar("gemini", "sem login")
    assert cadeia.motivo_das_falhas() == "Claude: sem fala Gemini: sem login"


def test_reiniciar_roda_so_o_que_falta_ou_tudo_quando_nada_faltava():
    parcial = Cadeia()
    parcial.concluir("claude")
    parcial.falhar("gemini", "x")
    assert retomar(parcial).a_analisar == ["gemini"]
    completa = Cadeia(faltam=[], falta_trechos=False)
    assert retomar(completa).a_analisar == ["claude", "gemini"]
    assert retomar(None).a_analisar == ["claude", "gemini"]


def test_pedir_de_novo_lembra_do_corte_que_ficou_devendo_trechos():
    anterior = Cadeia(faltam=[])
    anterior.comecar([])
    anterior.falhar("trechos", "1 corte ficou sem trechos.")
    nova = pedir_de_novo(anterior)
    nova.comecar([_corte("devendo")])
    assert nova.pede_trechos(_corte("devendo"))


def test_a_situacao_de_cada_etapa():
    cadeia = Cadeia()
    assert cadeia.situacao("claude", rodando=True) == "rodando"
    cadeia.concluir("claude")
    cadeia.falhar("gemini", "x")
    assert [cadeia.situacao(e, rodando=False) for e in ("claude", "gemini", "trechos")] == [
        "feita",
        "falhou",
        "pendente",
    ]
    ninguem = Cadeia(falta_trechos=False)
    assert ninguem.situacao("trechos", rodando=False) == "pendente"
