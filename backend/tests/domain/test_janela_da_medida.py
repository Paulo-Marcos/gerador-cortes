"""RN-65: a janela de 28 dias de cada vídeo, sem banco nem rede."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest
from app.domain.publicacao.janela_da_medida import (
    MAXIMO_DE_TENTATIVAS,
    VideoPorMedir,
    consultas_da_medida,
    dia_do_relatorio,
    proxima_tentativa,
    quando_foi_ao_ar,
)


def test_a_janela_tem_28_dias_contando_o_da_publicacao():
    [consulta] = consultas_da_medida(
        [VideoPorMedir("v", datetime(2026, 9, 1, 15))], ultimo_dia_completo=date(2026, 12, 1)
    )
    assert (consulta.inicio, consulta.fim) == (date(2026, 9, 1), date(2026, 9, 28))


def test_so_fecha_quando_o_youtube_processou_o_ultimo_dia_da_janela():
    videos = [VideoPorMedir("v", datetime(2026, 9, 1, 15))]
    assert consultas_da_medida(videos, date(2026, 9, 27)) == []
    assert len(consultas_da_medida(videos, date(2026, 9, 28))) == 1


def test_videos_do_mesmo_dia_vao_na_mesma_consulta_e_os_novos_primeiro():
    videos = [
        VideoPorMedir("velho", datetime(2026, 3, 1, 15)),
        VideoPorMedir("a", datetime(2026, 9, 1, 15)),
        VideoPorMedir("b", datetime(2026, 9, 1, 20)),
    ]
    consultas = consultas_da_medida(videos, date(2026, 12, 1))
    assert [c.video_ids for c in consultas] == [("a", "b"), ("velho",)]


def test_dia_com_mais_de_200_videos_se_divide():
    videos = [VideoPorMedir(f"v{i}", datetime(2026, 9, 1, 15)) for i in range(201)]
    consultas = consultas_da_medida(videos, date(2026, 12, 1))
    assert [len(c.video_ids) for c in consultas] == [200, 1]


def test_o_agendado_conta_de_quando_vai_ao_ar_e_nao_do_envio():
    enviado = datetime(2026, 9, 1, 12)
    assert quando_foi_ao_ar(enviado, datetime(2026, 9, 11, 18, tzinfo=UTC)) == datetime(
        2026, 9, 11, 18
    )
    # `publishedAt` que já traz a hora em que foi ao ar não anda para trás.
    assert quando_foi_ao_ar(datetime(2026, 9, 12), datetime(2026, 9, 11, tzinfo=UTC)) == datetime(
        2026, 9, 12
    )
    assert quando_foi_ao_ar(enviado, None) == enviado


@pytest.mark.parametrize(
    ("instante", "dia"),
    [
        (datetime(2026, 1, 10, 7, 59), date(2026, 1, 9)),  # inverno: UTC-8
        (datetime(2026, 1, 10, 8, 0), date(2026, 1, 10)),
        (datetime(2026, 7, 10, 6, 59), date(2026, 7, 9)),  # verão: UTC-7
        (datetime(2026, 7, 10, 7, 0), date(2026, 7, 10)),
        (datetime(2026, 3, 8, 7, 30), date(2026, 3, 7)),  # vira às 10h UTC de 8/3
        (datetime(2026, 3, 9, 7, 30), date(2026, 3, 9)),
        (datetime(2026, 11, 1, 7, 30), date(2026, 11, 1)),  # volta às 9h UTC de 1/11
        (datetime(2026, 11, 2, 7, 30), date(2026, 11, 1)),
    ],
)
def test_o_dia_e_o_do_relatorio_do_youtube(instante, dia):
    assert dia_do_relatorio(instante) == dia


def test_as_tentativas_se_espacam_e_acabam():
    agora = datetime(2026, 12, 1)
    esperas = [proxima_tentativa(n, agora) for n in range(1, MAXIMO_DE_TENTATIVAS + 1)]
    assert esperas == [agora + timedelta(days=d) for d in (1, 2, 4, 8)] + [None]
