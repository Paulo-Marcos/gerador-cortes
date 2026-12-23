"""O texto da cena decide quanto tempo ela fica em tela (D-1338, RN-56)."""

import pytest
from app.domain.corte.origem_da_cena import CONTRATO_DA_ORIGEM
from app.domain.corte.tempo_de_leitura import (
    dar_tempo_de_leitura,
    palavras_na_tela,
    tempo_de_leitura,
)

_FALA = [{"start": 0.0, "end": 300.0, "texto": "a fala do corte"}]


def _palavras(quantas: int) -> str:
    return " ".join(["palavra"] * quantas)


def _cena(quantas: int, inicio: float = 10.0, dura: float = 4.0, **campos) -> dict:
    return {
        "tipo": "enfase",
        "texto": _palavras(quantas),
        "inicio": inicio,
        "fim": inicio + dura,
        **campos,
    }


def test_texto_grande_em_quatro_segundos_ganha_o_tempo_de_ler():
    [cena] = dar_tempo_de_leitura([_cena(20)], _FALA)
    # 2 s para achar o card + 20 palavras a 2,5 por segundo.
    assert (cena["inicio"], cena["fim"]) == (10.0, 20.0)


def test_a_ia_pode_segurar_mais_do_que_a_leitura_pede():
    assert dar_tempo_de_leitura([_cena(3, dura=7.0)], _FALA) == [_cena(3, dura=7.0)]


def test_o_tempo_tem_teto():
    assert tempo_de_leitura(_cena(200)) == 15.0


def test_o_fim_para_um_segundo_antes_da_cena_seguinte():
    primeira, segunda = dar_tempo_de_leitura([_cena(20), _cena(2, inicio=17.0)], _FALA)
    assert primeira["fim"] == 16.0
    assert segunda["inicio"] == 17.0


def test_sem_espaco_ate_a_seguinte_a_cena_nao_encolhe():
    primeira, _ = dar_tempo_de_leitura([_cena(20), _cena(2, inicio=14.5)], _FALA)
    assert primeira["fim"] == 14.0


def test_o_fim_para_no_fim_da_fala_do_corte():
    fala = [{"start": "00:00:00", "end": "00:00:16"}]
    [cena] = dar_tempo_de_leitura([_cena(20)], fala)
    assert cena["fim"] == 16.0


def test_os_dois_pares_de_tempo_mudam_juntos():
    [cena] = dar_tempo_de_leitura([_cena(20, inicio_seg=10.0, fim_seg=14.0)], _FALA)
    assert cena["fim"] == cena["fim_seg"] == 20.0


@pytest.mark.parametrize("campos", [{"manual": True}, {"tipo": "pergunta_chat"}])
def test_a_manual_e_a_pergunta_do_chat_ficam_com_o_tempo_delas(campos):
    assert dar_tempo_de_leitura([_cena(20, **campos)], _FALA) == [_cena(20, **campos)]


def test_a_lista_conta_o_titulo_e_os_cinco_itens_que_a_tela_mostra():
    itens = [{"titulo": "dois termos", "detalhe": "mais tres palavras"}] * 6
    cena = {"tipo": "lista_enumerada", "texto": "O título", "itens": itens}
    assert palavras_na_tela(cena) == 2 + 5 * 5


def test_a_linha_do_tempo_conta_os_marcos():
    marcos = [{"data": "1921", "titulo": "A NEP"}]
    assert palavras_na_tela({"tipo": "linha_tempo", "texto": "Rússia", "marcos": marcos}) == 4


def test_o_que_a_tela_nao_mostra_nao_segura_a_cena():
    cena = {
        "tipo": "barra_inferior",
        "texto": "Duas palavras",
        "contexto": "fora do card",
        "fonte": "fora do card",
        "frase_da_fala": "a frase inteira que o apresentador disse",
        "motivo": "por que a cena existe",
    }
    assert palavras_na_tela(cena) == 2


def test_o_prompt_de_qualquer_canal_pede_texto_curto():
    # O contrato entra no prompt pelo código e passa pelo `.format` do scaffold.
    assert "No máximo 30 palavras por cena" in CONTRATO_DA_ORIGEM.format()
