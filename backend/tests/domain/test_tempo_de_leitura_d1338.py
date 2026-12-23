"""O texto da cena decide quanto tempo ela fica em tela (D-1338, RN-59)."""

import pytest
from app.domain.compartilhado.erros import PedidoInvalido
from app.domain.corte.tempo_de_leitura import (
    RITMO_PADRAO,
    RitmoDeLeitura,
    contrato_do_tamanho,
    dar_tempo_de_leitura,
    palavras_na_tela,
    ritmo_valido,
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


def test_a_duracao_longa_da_ia_tambem_para_antes_da_seguinte():
    primeira, segunda = dar_tempo_de_leitura([_cena(3, dura=14.0), _cena(2, inicio=18.0)], _FALA)
    assert primeira["fim"] == 17.0
    assert segunda["inicio"] == 18.0


def test_a_duracao_longa_da_ia_tambem_para_no_fim_da_fala():
    [cena] = dar_tempo_de_leitura([_cena(3, dura=14.0)], [{"start": 0.0, "end": 16.0}])
    assert cena["fim"] == 16.0


def test_a_ordem_em_que_a_ia_manda_as_cenas_nao_importa():
    segunda, primeira = dar_tempo_de_leitura([_cena(2, inicio=18.0), _cena(20)], _FALA)
    assert primeira["fim"] == 17.0
    assert segunda["inicio"] == 18.0


def test_perto_demais_da_seguinte_a_cena_fica_o_minimo_e_nao_some():
    primeira, _ = dar_tempo_de_leitura([_cena(20, dura=14.0), _cena(2, inicio=11.0)], _FALA)
    assert primeira["fim"] == 14.0


def test_a_manual_vizinha_limita_a_cena_sem_entrar_na_conta():
    manual = _cena(20, inicio=18.0, manual=True)
    [cena] = dar_tempo_de_leitura([_cena(20, dura=14.0)], _FALA, vizinhas=[manual])
    assert cena["fim"] == 17.0


def test_sem_transcricao_o_tempo_fica_como_veio():
    assert dar_tempo_de_leitura([_cena(20)], []) == [_cena(20)]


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


# Um campo com um número de palavras só dele: a soma diz quais entraram.
_TODOS_OS_CAMPOS = {
    campo: _palavras(2**i)
    for i, campo in enumerate(
        ("texto", "subtexto", "contexto", "autor", "obra", "ano", "rotuloA", "rotuloB")
        + ("numero", "fonte", "motivo", "frase_da_fala", "quem_disse")
    )
}


@pytest.mark.parametrize(
    ("tipo", "campos"),
    [
        ("enfase", "texto subtexto contexto"),
        ("card_informacao", "texto subtexto contexto"),
        ("barra_inferior", "texto subtexto"),
        ("citacao_autor", "texto autor obra ano"),
        ("comparativo_contraponto", "rotuloA texto rotuloB subtexto"),
        ("comparativo_enfase", "rotuloA texto rotuloB subtexto"),
        ("destaque_numerico", "subtexto numero contexto fonte"),
        ("ficha_biografica", "texto subtexto contexto ano obra fonte"),
        ("fonte_referencia", "fonte subtexto"),
        ("marco_historico", "texto subtexto contexto ano obra"),
    ],
)
def test_cada_tipo_conta_so_os_campos_que_o_card_mostra(tipo, campos):
    esperado = sum(len(_TODOS_OS_CAMPOS[campo].split()) for campo in campos.split())
    assert palavras_na_tela({"tipo": tipo, **_TODOS_OS_CAMPOS}) == esperado


@pytest.mark.parametrize("tipo", ["destaque_numerico", "fonte_referencia"])
def test_o_texto_conta_quando_e_ele_que_o_card_mostra_no_lugar(tipo):
    assert palavras_na_tela({"tipo": tipo, "texto": "três palavras aqui"}) == 3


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


def test_canal_de_ritmo_rapido_segura_menos_a_mesma_cena():
    rapido = RitmoDeLeitura(palavras_por_minuto=240, tempo_maximo_seg=8)
    assert tempo_de_leitura(_cena(20), rapido) == 7.0
    [cena] = dar_tempo_de_leitura([_cena(20)], _FALA, rapido)
    assert cena["fim"] == 17.0


def test_o_maximo_do_canal_vale_tambem_para_a_duracao_da_ia():
    [cena] = dar_tempo_de_leitura([_cena(3, dura=7.0)], _FALA, RitmoDeLeitura(150, 6))
    assert cena["fim"] == 16.0


@pytest.mark.parametrize(
    ("ritmo", "palavras"),
    [(RITMO_PADRAO, 30), (RitmoDeLeitura(240, 8), 20), (RitmoDeLeitura(90, 6), 5)],
)
def test_o_prompt_pede_o_texto_que_cabe_no_tempo_do_canal(ritmo, palavras):
    # O contrato entra no prompt pelo código e passa pelo `.format` do scaffold.
    contrato = contrato_do_tamanho(ritmo).format()
    assert f"No máximo {palavras} palavras por cena" in contrato
    assert f"a {ritmo.palavras_por_minuto} palavras por minuto" in contrato
    assert f"até {ritmo.tempo_maximo_seg} segundos" in contrato


@pytest.mark.parametrize(("ppm", "teto"), [(90, 6), (240, 30)])
def test_os_limites_do_ritmo_sao_aceitos(ppm, teto):
    assert ritmo_valido(ppm, teto) == RitmoDeLeitura(ppm, teto)


@pytest.mark.parametrize(
    ("ppm", "teto", "recado"),
    [(89, 15, "90 a 240"), (241, 15, "90 a 240"), (150, 5, "6 a 30"), (150, 31, "6 a 30")],
)
def test_ritmo_fora_dos_limites_e_recusado(ppm, teto, recado):
    with pytest.raises(PedidoInvalido, match=recado):
        ritmo_valido(ppm, teto)
