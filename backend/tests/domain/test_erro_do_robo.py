"""RN-55: a categoria de cada passo do robô e a contagem por semana (#580)."""

from __future__ import annotations

from datetime import date

import pytest
from app.domain.publicacao import business_suite_reels, instagram_reels, tiktok_studio
from app.domain.publicacao.erro_do_robo import (
    REDES_DO_ROBO,
    SEM_O_MP4,
    SEMANAS_NA_TELA,
    CategoriaDoErro,
    ErroContado,
    categoria_do_passo,
    contar_por_semana,
    primeira_semana_na_tela,
)
from app.domain.publicacao.publicacao import Plataforma

PAGINA = CategoriaDoErro.PAGINA_MUDOU
LOGIN = CategoriaDoErro.LOGIN
OUTRO = CategoriaDoErro.OUTRO

ESPERADO = {
    tiktok_studio: {
        "abrir": OUTRO,
        "sessao": LOGIN,
        "arquivo": PAGINA,
        "processamento": OUTRO,
        "legenda": PAGINA,
        "capa": PAGINA,
        "agendamento": PAGINA,
        "revisao": OUTRO,
        "publicar": OUTRO,
    },
    instagram_reels: {
        "abrir": OUTRO,
        "sessao": LOGIN,
        "compositor": PAGINA,
        "arquivo": PAGINA,
        "recorte": PAGINA,
        "avancar": PAGINA,
        "capa": PAGINA,
        "legenda": PAGINA,
        "revisao": OUTRO,
        "publicar": OUTRO,
    },
    business_suite_reels: {
        "abrir": OUTRO,
        "sessao": LOGIN,
        "conta": LOGIN,
        "arquivo": PAGINA,
        "legenda": PAGINA,
        "capa": PAGINA,
        "avancar": PAGINA,
        "agendamento": PAGINA,
        "revisao": OUTRO,
        "publicar": OUTRO,
    },
}


@pytest.mark.parametrize("robo", ESPERADO, ids=lambda m: m.__name__.rsplit(".", 1)[-1])
def test_cada_passo_dos_tres_robos_tem_a_categoria_decidida(robo):
    """Passo novo num robô cai aqui: alguém precisa dizer em que categoria ele conta."""
    assert {p.value: categoria_do_passo(p) for p in robo.Passo} == ESPERADO[robo]


def test_o_mp4_que_sumiu_do_disco_nao_e_pagina_que_mudou():
    assert categoria_do_passo("arquivo", SEM_O_MP4) is OUTRO
    assert categoria_do_passo("arquivo", "Timeout 5000ms") is PAGINA


def test_so_as_redes_com_robo_entram_na_conta():
    assert set(Plataforma) - REDES_DO_ROBO == {Plataforma.YOUTUBE_SHORTS}


# 22/12/2026 é uma terça; a semana dela vai de 21 (segunda) a 27 (domingo).
HOJE = date(2026, 12, 22)


def _erro(dia: date, categoria=PAGINA, resolvido=False) -> ErroContado:
    return ErroContado(dia, categoria, resolvido)


def test_a_semana_vai_de_segunda_a_domingo():
    atual, passada = contar_por_semana(
        [_erro(date(2026, 12, 21)), _erro(date(2026, 12, 20)), _erro(date(2026, 12, 14))], HOJE
    )[:2]

    assert (atual.inicio, atual.fim, atual.total) == (date(2026, 12, 21), date(2026, 12, 27), 1)
    assert (passada.inicio, passada.fim, passada.total) == (
        date(2026, 12, 14),
        date(2026, 12, 20),
        2,
    )


def test_conta_cada_categoria_e_o_total_e_a_soma_delas():
    semana = contar_por_semana(
        [_erro(HOJE), _erro(HOJE), _erro(HOJE, LOGIN), _erro(HOJE, CategoriaDoErro.SEM_CATEGORIA)],
        HOJE,
    )[0]

    assert semana.por_categoria == {
        CategoriaDoErro.PAGINA_MUDOU: 2,
        CategoriaDoErro.NAVEGADOR: 0,
        CategoriaDoErro.LOGIN: 1,
        CategoriaDoErro.API: 0,
        CategoriaDoErro.OUTRO: 0,
        CategoriaDoErro.SEM_CATEGORIA: 1,
    }
    assert semana.total == 4


def test_o_que_se_resolveu_sozinho_conta_a_parte():
    semana = contar_por_semana(
        [_erro(HOJE, CategoriaDoErro.NAVEGADOR, resolvido=True), _erro(HOJE)], HOJE
    )[0]

    assert (semana.total, semana.resolvidos_sozinhos) == (1, 1)
    assert semana.por_categoria[CategoriaDoErro.NAVEGADOR] == 0


def test_mostra_oito_semanas_com_zero_nas_vazias_e_sem_o_que_e_mais_antigo():
    primeira = primeira_semana_na_tela(HOJE)
    semanas = contar_por_semana([_erro(primeira), _erro(date(2026, 11, 1))], HOJE)

    assert len(semanas) == SEMANAS_NA_TELA == 8
    assert semanas[-1].inicio == primeira == date(2026, 11, 2)
    assert [s.total for s in semanas] == [0, 0, 0, 0, 0, 0, 0, 1]
