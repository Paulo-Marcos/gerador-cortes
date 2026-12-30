"""RN-86: os horários sugeridos por rede e a origem de cada sugestão."""

from __future__ import annotations

import pytest
from app.domain.publicacao.desempenho_por_horario import (
    DesempenhoPorHorario,
    FaixaDeHora,
    Resultado,
    Situacao,
)
from app.domain.publicacao.escalonamento import (
    DESTINOS_ESCALONADOS,
    PADRAO_DO_PUBLICO,
    PADRAO_POR_DESTINO,
    FaixaDoPublico,
    Intensidade,
    ParametrosDoDestino,
    validar_parametros,
    validar_referencia,
)
from app.domain.publicacao.estudos_de_horario import ESTUDOS
from app.domain.publicacao.sugestao_de_horarios import Origem, sugerir_horarios

OITO_POR_DIA = ParametrosDoDestino(("12:00", "18:00"), 4, 8, 15)
TRES_POR_DIA = PADRAO_POR_DESTINO["youtube_shorts"]
ESTUDO = ESTUDOS["youtube_shorts"].faixas


def _desempenho(**horas: Situacao) -> DesempenhoPorHorario:
    por_hora = {int(nome[1:]): situacao for nome, situacao in horas.items()}
    faixas = tuple(
        FaixaDeHora(h, h + 1, Resultado(por_hora.get(h, Situacao.SEM_DADO), 20, 20), (h,))
        for h in range(24)
    )
    return DesempenhoPorHorario(videos=100, sem_base=0, horas=faixas, dias=())


def _sugerir(atual=TRES_POR_DIA, **campos):
    return sugerir_horarios(atual, **({"estudo": ESTUDO} | campos))


def _minutos(blocos):
    return [int(b[:2]) * 60 + int(b[3:]) for b in blocos]


def _espacos(blocos):
    m = _minutos(blocos)
    return [b - a for a, b in zip(m, m[1:], strict=False)]


def test_oito_longos_se_espalham_a_partir_do_pico_do_publico():
    s = _sugerir(OITO_POR_DIA, grade=PADRAO_DO_PUBLICO)
    assert s.parametros.blocos == (
        "12:00", "13:30", "15:00", "16:30", "18:00", "19:30", "21:00", "22:30",
    )  # fmt: skip
    assert (s.parametros.itens_por_bloco, s.parametros.teto_por_dia) == (1, 8)
    assert s.parametros.intervalo_minimo_min == 90


def test_poucos_por_dia_ficam_todos_no_pico_e_bem_espacados():
    blocos = _sugerir(grade=PADRAO_DO_PUBLICO).parametros.blocos
    assert all(15 * 60 <= m < 23 * 60 for m in _minutos(blocos))
    assert _espacos(blocos) == [180, 180]


def test_um_por_dia_sai_no_meio_do_pico_e_nao_na_ponta():
    um = ParametrosDoDestino(("12:00",), 1, 1, 15)
    (hora,) = _minutos(_sugerir(um, grade=PADRAO_DO_PUBLICO).parametros.blocos)
    assert 18 * 60 <= hora <= 20 * 60


def test_a_ordem_de_forca_das_origens():
    acima = _desempenho(h20=Situacao.ACIMA)
    assert _sugerir().origem is Origem.ESTUDOS
    assert _sugerir(grade_padrao=PADRAO_DO_PUBLICO).origem is Origem.GRADE_PADRAO
    as_duas = _sugerir(grade=[], grade_padrao=PADRAO_DO_PUBLICO)
    assert as_duas.origem is Origem.GRADE
    assert _sugerir(grade=PADRAO_DO_PUBLICO).origem is Origem.GRADE
    assert _sugerir(grade=PADRAO_DO_PUBLICO, desempenho=acima).origem is Origem.CANAL


@pytest.mark.parametrize(
    "situacao", [Situacao.SEM_DADO, Situacao.POUCOS_DADOS, Situacao.SEM_DIFERENCA]
)
def test_canal_sem_conclusao_nao_vira_origem_nem_muda_a_sugestao(situacao):
    inconclusivo = _desempenho(**{f"h{h}": situacao for h in range(24)})
    com, sem = (_sugerir(grade=PADRAO_DO_PUBLICO, desempenho=d) for d in (inconclusivo, None))
    assert com == sem


def test_hora_que_rendeu_abaixo_sai_e_a_que_rendeu_acima_entra():
    canal = _desempenho(h9=Situacao.ACIMA, h18=Situacao.ABAIXO, h19=Situacao.ABAIXO)
    horas = {
        m // 60
        for m in _minutos(_sugerir(grade=PADRAO_DO_PUBLICO, desempenho=canal).parametros.blocos)
    }
    assert 9 in horas
    assert not horas & {18, 19}


def test_hora_nunca_usada_continua_podendo_ser_sugerida():
    canal = _desempenho(h12=Situacao.ABAIXO)
    blocos = _sugerir(grade=PADRAO_DO_PUBLICO, desempenho=canal).parametros.blocos
    assert all(m >= 15 * 60 for m in _minutos(blocos))


@pytest.mark.parametrize("situacao", [Situacao.ABAIXO, Situacao.ACIMA])
def test_na_faixa_larga_so_a_hora_com_video_muda(situacao):
    def desempenho(horas_usadas):
        faixa = FaixaDeHora(12, 16, Resultado(situacao, 20, 20), horas_usadas)
        return DesempenhoPorHorario(videos=20, sem_base=0, horas=(faixa,), dias=())

    grade = [FaixaDoPublico(d, 12, 16, Intensidade.MEDIO) for d in range(7)]
    um = ParametrosDoDestino(("12:00",), 1, 1, 15)
    ((hora,), (com_todas,)) = (
        _minutos(_sugerir(um, grade=grade, desempenho=desempenho(usadas)).parametros.blocos)
        for usadas in ((12, 13, 14), (12, 13, 14, 15))
    )
    # Abaixo, sobra a hora que ninguém testou; acima, ela não ganha carona.
    assert (hora // 60 == 15) is (situacao is Situacao.ABAIXO)
    assert com_todas // 60 != 15


def test_a_sugestao_mantem_os_dias_que_o_operador_escolheu():
    dias = frozenset({1, 3})
    atual = ParametrosDoDestino(("12:00",), 1, 1, 15, dias)
    assert _sugerir(atual).parametros.dias_ativos == dias


@pytest.mark.parametrize(
    ("vertical", "horas_ocupadas"),
    [
        (PADRAO_POR_DESTINO["tiktok"], ["16:00", "19:00", "22:00"]),
        (ParametrosDoDestino(("18:00",), 3, 3, 60), ["18:00", "19:00", "20:00"]),
    ],
)
def test_as_duas_filas_do_tiktok_nao_saem_coladas(vertical, horas_ocupadas):
    s = _sugerir(
        PADRAO_POR_DESTINO["tiktok_horizontal"], grade=PADRAO_DO_PUBLICO, outra_fila=vertical
    )
    ocupadas = _minutos(horas_ocupadas)
    assert min(abs(a - b) for a in _minutos(s.parametros.blocos) for b in ocupadas) >= 60


def test_so_os_dias_ativos_contam():
    grade = [
        FaixaDoPublico(d, 8 if d >= 5 else 20, 10 if d >= 5 else 22, Intensidade.FORTE)
        for d in range(7)
    ]
    so_fim_de_semana = ParametrosDoDestino(("12:00",), 1, 1, 15, frozenset({5, 6}))
    (hora,) = _minutos(_sugerir(so_fim_de_semana, grade=grade).parametros.blocos)
    assert 8 * 60 <= hora < 10 * 60


def test_quando_nao_cabe_o_espaco_diminui_antes_de_ir_para_a_madrugada():
    doze = ParametrosDoDestino(tuple(f"{h:02d}:00" for h in range(8, 20)), 1, 12, 60)
    blocos = _sugerir(doze, grade=PADRAO_DO_PUBLICO).parametros.blocos
    assert len(blocos) == 12
    assert min(_minutos(blocos)) >= 9 * 60
    assert min(_espacos(blocos)) == 60


def test_grade_sem_hora_boa_ainda_devolve_a_quantidade():
    assert len(_sugerir(grade=[]).parametros.blocos) == 3


def test_teto_menor_que_os_blocos_vale():
    atual = ParametrosDoDestino(("12:00", "18:00"), 4, 5, 15)
    assert len(_sugerir(atual, grade=PADRAO_DO_PUBLICO).parametros.blocos) == 5


@pytest.mark.parametrize("destino", DESTINOS_ESCALONADOS)
def test_toda_rede_tem_estudo_com_fonte_e_sugestao_que_a_rede_aceita(destino):
    estudo = ESTUDOS[destino]
    assert estudo.url.startswith("https://") and estudo.fonte and estudo.resumo
    validar_referencia(estudo.faixas)
    s = sugerir_horarios(PADRAO_POR_DESTINO[destino], estudo=estudo.faixas)
    validar_parametros(s.parametros, destino)
    assert min(_minutos(s.parametros.blocos)) >= 7 * 60
