"""RN-80: o ponto do motivo na live e no vídeo que a Pós toca, e o porquê quando falta."""

import pytest
from app.domain.compartilhado.tempo_da_live import instante_no_bruto, mesmos_trechos
from app.domain.corte.motivos_no_bruto import ligar_ao_bruto

TRECHOS = [(100.0, 110.0), (120.0, 140.0)]


def _tempos(momento, da_nota=TRECHOS, do_video=TRECHOS) -> tuple:
    a = ligar_ao_bruto([{"momento": momento}], da_nota, do_video)[0]
    return a["momento_na_live_seg"], a["momento_no_bruto_seg"], a["sem_momento_no_bruto"]


@pytest.mark.parametrize(
    ("momento", "na_live", "no_bruto"),
    # 10 s é a emenda; 30 s, o fim; 31 s, o arredondamento da última fala.
    [
        ("00:07", 107, 7),
        ("00:10", 120, 10),
        ("00:15", 125, 15),
        ("00:30", 140, 30),
        ("00:31", 140, 30),
    ],
)
def test_no_bruto_que_foi_avaliado_o_tempo_e_o_que_a_nota_escreveu(momento, na_live, no_bruto):
    assert _tempos(momento) == (na_live, no_bruto, None)


def test_em_outro_bruto_o_ponto_segue_a_fala():
    # Saíram mais 4 s antes do ponto; a fala é a mesma.
    assert _tempos("00:15", do_video=[(104.0, 110.0), (120.0, 140.0)]) == (125, 11, None)


def test_com_os_blocos_em_outra_ordem_o_ponto_segue_a_fala():
    assert _tempos("00:15", do_video=[(120.0, 140.0), (100.0, 110.0)]) == (125, 5, None)


def test_a_fala_que_saiu_do_video_de_agora_nao_ganha_tempo():
    assert _tempos("00:15", do_video=[(100.0, 110.0), (130.0, 140.0)]) == (125, None, "removido")


@pytest.mark.parametrize("momento", ["", None, "no fim", "+00:05"])
def test_motivo_sem_ponto_diz_que_nao_tem_tempo(momento):
    assert _tempos(momento) == (None, None, "sem_tempo")


def test_tempo_alem_do_fim_nao_e_deste_video():
    assert _tempos("09:00") == (140, None, "sem_tempo")


def test_nota_sem_os_trechos_e_video_desconhecido_dizem_por_que():
    assert _tempos("00:15", da_nota=[]) == (None, None, "nota_antiga")
    assert _tempos("00:15", do_video=None) == (125, None, "video_desconhecido")


def test_instante_no_bruto_no_vao_entre_trechos_e_none():
    assert instante_no_bruto(115.0, TRECHOS) is None
    assert instante_no_bruto(99.0, TRECHOS) is None
    assert instante_no_bruto(110.0, [(100.0, 110.0)]) == 10.0


def test_mesmos_trechos_tolera_so_o_arredondamento():
    assert mesmos_trechos(TRECHOS, [[100.005, 110.0], [120.0, 140.0]])
    assert not mesmos_trechos(TRECHOS, [(100.1, 110.0), (120.0, 140.0)])
    assert not mesmos_trechos(TRECHOS, TRECHOS[:1])
