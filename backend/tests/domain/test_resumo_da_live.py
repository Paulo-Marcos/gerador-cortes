"""RN-93: o que se aceita da IA para o resumo da live."""

from itertools import islice

import pytest
from app.domain.compartilhado.erros import PedidoInvalido
from app.domain.compartilhado.fala_da_live import Fala
from app.domain.passagem.montagem import PapelDaPassagem
from app.domain.passagem.passagem_guardada import (
    TAMANHO_DO_NOME_DO_TEMA,
    Intervalo,
    intervalo_da_passagem,
)
from app.domain.passagem.resumo_da_live import (
    DURACAO_DE_FABRICA,
    DuracaoAlvo,
    RespostaRecusada,
    exigir_fala_para_o_alvo,
    ler_candidatas,
    ler_roteiro,
    nomes_do_tema,
    repartir,
    texto_das_falas,
    tirar_as_recusadas,
)

ALVO = DuracaoAlvo(2, 3)
# Dez minutos de live em falas de 5 s, coladas.
FALAS = [Fala(i, i * 5.0, i * 5.0 + 5, f"fala {i}") for i in range(120)]


def _item(de, ate, pergunta="", papel="desenvolvimento"):
    return {"da_fala": de, "ate_fala": ate, "pergunta": pergunta, "papel": papel}


def _resposta(*itens, ultima=119):
    return {"passagens": list(itens), "ultima_fala": ultima}


def _bom():
    return [
        _item(60, 69, "O que mudou?", "abertura"),
        _item(0, 9, "Como começou?", "contexto"),
        _item(20, 29, "E quem discorda?", "contraponto"),
    ]


def _recusa(*itens, falas=FALAS, **resto) -> str:
    with pytest.raises(RespostaRecusada) as erro:
        ler_roteiro(_resposta(*itens, **resto), falas, ALVO)
    return str(erro.value)


def test_as_passagens_saem_na_ordem_da_ia_com_o_tempo_das_falas():
    momentos = ler_roteiro(_resposta(*_bom()), FALAS, ALVO)
    assert [(m.inicio_seg, m.fim_seg) for m in momentos] == [(300, 350), (0, 50), (100, 150)]
    assert momentos[0].pergunta == "O que mudou?"
    assert momentos[2].papel == PapelDaPassagem.CONTRAPONTO


def test_o_papel_com_acento_vale():
    itens = [*_bom()[:2], _item(20, 29, "E no fim?", "Conclusão")]
    assert ler_roteiro(_resposta(*itens), FALAS, ALVO)[2].papel == PapelDaPassagem.CONCLUSAO


@pytest.mark.parametrize(
    ("troca", "motivo"),
    [
        (_item(20, 20, "E quem discorda?"), "menos de 10 segundos"),
        (_item(20, 29, "x" * 301), "passa de 300 caracteres"),
        (_item(20, 29, "E aí?", "vilão"), "sem um papel que exista"),
        (_item(5, 14, "E aí?"), "se cruzam"),
        (_item(20, 29, " como  COMEÇOU? "), "2 pergunta(s) diferente(s)"),
        (_item(20, 119, "E aí?"), "longe dos 2 a 3 minutos"),
    ],
)
def test_o_roteiro_que_nao_serve_e_recusado_com_o_motivo(troca, motivo):
    assert motivo in _recusa(*_bom()[:2], troca)


def test_a_recusa_diz_tudo_o_que_esta_errado_de_uma_vez():
    recusa = _recusa(_item(0, 0), _item(0, 3, "a?"))
    for motivo in ("menos de 10", "se cruzam", "pergunta(s)", "longe dos"):
        assert motivo in recusa


@pytest.mark.parametrize(
    "item", [_item(0, 500), _item(-1, 5), _item("x", 5), _item(True, 5), {"pergunta": "a?"}]
)
def test_a_fala_que_nao_existe_e_recusada(item):
    assert "não estava no pedido" in _recusa(item)


def test_a_passagem_ao_contrario_e_recusada():
    assert "acaba antes de começar" in _recusa(_item(9, 3))


@pytest.mark.parametrize("passagens", [None, [], "texto", [1]])
def test_sem_lista_de_passagens_e_recusada(passagens):
    with pytest.raises(RespostaRecusada, match="lista de passagens"):
        ler_roteiro({"passagens": passagens, "ultima_fala": 119}, FALAS, ALVO)


def test_quem_nao_leu_ate_o_fim_e_recusado():
    assert "até o fim" in _recusa(*_bom(), ultima=80)


def test_a_passagem_nao_atravessa_o_que_foi_recusado():
    sem_o_meio = [f for f in FALAS if f.numero not in (4, 5)]
    assert "atravessa um pedaço que ficou de fora" in _recusa(*_bom(), falas=sem_o_meio)
    assert texto_das_falas(sem_o_meio).count("aqui a live pula") == 1


def test_a_passagem_nao_atravessa_um_intervalo_sem_fala():
    depois = [Fala(f.numero, f.inicio_seg + 60, f.fim_seg + 60, f.texto) for f in FALAS[5:]]
    assert "intervalo sem fala" in _recusa(*_bom(), falas=[*FALAS[:5], *depois])


def test_o_recusado_sai_e_o_que_outro_corte_mantem_fica():
    ficam = tirar_as_recusadas(FALAS[:10], [Intervalo(0, 30)], [Intervalo(10, 20)])
    assert [f.numero for f in ficam] == [2, 3, 6, 7, 8, 9]


def test_as_partes_cabem_no_limite_e_nao_perdem_fala():
    partes = repartir(FALAS, 500)
    assert len(partes) > 1
    assert all(len(texto_das_falas(parte)) <= 500 for parte in partes)
    assert [f for parte in partes for f in parte] == FALAS


def test_as_candidatas_de_uma_parte_vem_em_ordem_e_sem_repetir():
    resposta = _resposta(_item(10, 12), _item(2, 3), _item(11, 13))
    assert [f.numero for f in ler_candidatas(resposta, FALAS)] == [2, 3, 10, 11, 12, 13]


def test_uma_parte_pode_nao_ter_nenhum_bom_momento():
    assert ler_candidatas(_resposta(), FALAS) == []


@pytest.mark.parametrize(("minimo", "maximo"), [(1, 5), (8, 8), (12, 8), (8, 61)])
def test_a_duracao_sem_sentido_e_recusada(minimo, maximo):
    with pytest.raises(PedidoInvalido, match="2 a 60 minutos"):
        DuracaoAlvo(minimo, maximo)


def test_a_duracao_de_fabrica_vai_de_8_a_12_com_folga():
    assert (DURACAO_DE_FABRICA.min_min, DURACAO_DE_FABRICA.max_min) == (8, 12)
    assert DURACAO_DE_FABRICA.aceita(7 * 60)
    assert not DURACAO_DE_FABRICA.aceita(6 * 60)
    assert not DURACAO_DE_FABRICA.aceita(15 * 60)


def test_a_live_com_pouca_fala_e_recusada_antes_da_ia():
    exigir_fala_para_o_alvo(FALAS, DURACAO_DE_FABRICA)
    with pytest.raises(PedidoInvalido, match="Sobram só 2 min"):
        exigir_fala_para_o_alvo(FALAS[:24], DURACAO_DE_FABRICA)


def test_cada_resumo_ganha_um_nome_que_cabe_no_tema():
    assert list(islice(nomes_do_tema("A live", ""), 2)) == ["Resumo: A live", "Resumo: A live (2)"]
    assert next(nomes_do_tema("", "2026-01-02")) == "Resumo: live 2026-01-02"
    for nome in islice(nomes_do_tema("t" * 200, ""), 12):
        assert len(nome) <= TAMANHO_DO_NOME_DO_TEMA


def test_sem_corte_o_intervalo_so_precisa_caber_na_live():
    intervalo = intervalo_da_passagem(10, 20, corte=None, duracao_da_live_seg=60)
    assert intervalo == Intervalo(10, 20)
    with pytest.raises(PedidoInvalido, match="fim da live"):
        intervalo_da_passagem(10, 90, corte=None, duracao_da_live_seg=60)
