"""D-1308: de onde a live em erro recomeça.

O status `erro` não guarda onde a live falhou: download, transcrição e análise
caem todos nele. A regra lê o que a live já tem e recomeça do ativo mais
adiantado, sem refazer o que custou caro (o download de horas, a transcrição de
dezenas de minutos).
"""

import pytest
from app.domain.projeto.retomada_da_live import (
    EtapaDaRetomada,
    escolher_etapa_da_retomada,
    tem_transcricao_gravada,
)


def test_com_transcricao_refaz_a_analise_mesmo_sem_o_video():
    # A análise lê só a transcrição: a mídia limpa não obriga a baixar de novo.
    assert (
        escolher_etapa_da_retomada(tem_transcricao=True, tem_video_no_disco=False)
        is EtapaDaRetomada.ANALISAR
    )
    assert (
        escolher_etapa_da_retomada(tem_transcricao=True, tem_video_no_disco=True)
        is EtapaDaRetomada.ANALISAR
    )


def test_com_o_video_e_sem_transcricao_refaz_a_transcricao():
    assert (
        escolher_etapa_da_retomada(tem_transcricao=False, tem_video_no_disco=True)
        is EtapaDaRetomada.TRANSCREVER
    )


def test_sem_nada_baixa_de_novo():
    assert (
        escolher_etapa_da_retomada(tem_transcricao=False, tem_video_no_disco=False)
        is EtapaDaRetomada.BAIXAR
    )


@pytest.mark.parametrize("bruto", [None, "", "   ", "[]", " [ ] "])
def test_transcricao_vazia_nao_conta(bruto):
    # A ingestão grava "[]" junto com o vídeo antes de transcrever no computador.
    assert tem_transcricao_gravada(bruto) is False


def test_transcricao_com_segmentos_conta():
    assert tem_transcricao_gravada('[{"start": 0, "end": 2, "text": "oi"}]') is True
