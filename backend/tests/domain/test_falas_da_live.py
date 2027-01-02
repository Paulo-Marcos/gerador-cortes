"""RN-93: a transcrição separada onde a fala para."""

import pytest
from app.domain.projeto.falas_da_live import FALA_LONGA_SEG, separar_em_falas


def _linha(inicio, fim, texto, palavras=None):
    linha = {"start": inicio, "end": fim, "texto": texto}
    return {**linha, "palavras": palavras} if palavras else linha


def _ditas(*ditas):
    """Palavras com o tempo de cada uma: (texto, início, fim)."""
    palavras = [{"texto": t, "inicio_seg": i, "fim_seg": f} for t, i, f in ditas]
    return _linha(ditas[0][1], ditas[-1][2], " ".join(d[0] for d in ditas), palavras)


def test_a_fala_acaba_no_ponto_e_nao_na_quebra_da_linha_da_legenda():
    falas = separar_em_falas(
        [_linha(0, 4, "O voto foi contra."), _linha(4, 8, "E eu explico"), _linha(8, 12, "agora.")]
    )
    assert [f.texto for f in falas] == ["O voto foi contra.", "E eu explico agora."]
    assert [f.numero for f in falas] == [0, 1]


def test_sem_pontuacao_a_fala_acaba_no_respiro():
    falas = separar_em_falas(
        [_ditas(("primeira", 0, 1), ("ideia", 1.1, 2), ("segunda", 3, 4), ("ideia", 4.1, 5))]
    )
    assert [f.texto for f in falas] == ["primeira ideia", "segunda ideia"]


def test_a_sobra_da_borda_fica_dentro_do_respiro():
    antes, depois = separar_em_falas([_ditas(("fim.", 1, 2), ("volta", 2.1, 3))])
    assert 2 < antes.fim_seg <= depois.inicio_seg < 2.1


def test_a_sobra_nao_passa_do_comeco_da_live():
    assert separar_em_falas([_ditas(("oi", 0, 1))])[0].inicio_seg == 0


def test_marca_de_som_nao_e_fala():
    falas = separar_em_falas([_linha(0, 5, "[música]"), _linha(5, 9, "Boa noite.")])
    assert [f.texto for f in falas] == ["Boa noite."]


def test_a_fala_sem_ponto_e_sem_respiro_se_divide():
    falas = separar_em_falas(
        [_linha(s, s + 4, "uma frase que não acaba") for s in range(0, 120, 4)]
    )
    assert len(falas) > 3
    assert all(f.duracao_seg <= FALA_LONGA_SEG + 1 for f in falas)
    assert " ".join(f.texto for f in falas).count("acaba") == 30


@pytest.mark.parametrize("transcricao", [[], [_linha(0, 5, "[aplausos]")]])
def test_sem_fala_nao_ha_o_que_separar(transcricao):
    assert separar_em_falas(transcricao) == []
