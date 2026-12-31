"""RN-80: a nota do corte diz onde cada motivo toca no vídeo da Pós, e em qual vídeo."""

import json
from datetime import datetime

import pytest
from app.infrastructure import trechos_do_bruto
from app.models import AvaliacaoBruto, Corte
from app.services import avaliacao_bruto as servico
from app.services import video_da_pos

DA_NOTA = [[0.0, 30.0], [50.0, 100.0]]


@pytest.fixture
def disco(tmp_path, monkeypatch):
    """O que está no disco: `bruto` e `final` são os trechos de cada um, ou `None`."""

    def por(bruto=None, final=None, com_registro=True):
        arquivo = tmp_path / "clip_raw_A.mkv"
        if bruto is not None and com_registro:
            trechos_do_bruto.gravar(arquivo, bruto)
        achado = arquivo if bruto is not None else None
        monkeypatch.setattr(video_da_pos, "bruto_em_disco", lambda *_: achado)
        monkeypatch.setattr(servico, "bruto_em_disco", lambda *_: achado)
        monkeypatch.setattr(video_da_pos, "trechos_do_final", lambda _: final)

    return por


def _nota(trechos=DA_NOTA) -> dict:
    registro = AvaliacaoBruto(
        id="a1",
        corte_id="c1",
        projeto_id="p1",
        nota=3,
        veredito="aceitavel",
        apontamentos=json.dumps([{"tipo": "repeticao", "gravidade": "leve", "momento": "00:35"}]),
        trechos=json.dumps(trechos),
        criado_em=datetime(2026, 1, 1),
        lido_em=datetime(2100, 1, 1),
    )
    return servico._da_ultima(registro, Corte(id="c1", projeto_id="p1", arquivo_clip_path="x"))


def _resumo(nota: dict) -> tuple:
    motivo = nota["apontamentos"][0]
    return (
        nota["video_na_pos"],
        nota["mesmos_trechos"],
        motivo["momento_no_bruto_seg"],
        motivo["sem_momento_no_bruto"],
    )


def test_com_o_bruto_avaliado_em_disco_o_tempo_e_o_da_nota(disco):
    disco(bruto=[(0.0, 30.0), (50.0, 100.0)])
    nota = _nota()
    assert _resumo(nota) == ("raw", True, 35.0, None)
    assert nota["apontamentos"][0]["momento_na_live_seg"] == 55.0


def test_com_outro_bruto_em_disco_o_tempo_se_converte_e_a_nota_avisa(disco):
    disco(bruto=[(10.0, 30.0), (50.0, 100.0)])
    assert _resumo(_nota()) == ("raw", False, 25.0, None)


def test_o_bruto_vem_antes_do_final_mesmo_que_o_final_seja_o_da_nota(disco):
    disco(bruto=[(10.0, 30.0), (50.0, 100.0)], final=DA_NOTA)
    assert _resumo(_nota())[0] == "raw"


def test_o_que_o_bruto_de_agora_removeu_nao_tem_tempo(disco):
    disco(bruto=[(0.0, 30.0), (60.0, 100.0)])
    assert _resumo(_nota()) == ("raw", False, None, "removido")


def test_sem_o_bruto_o_final_serve_so_com_os_mesmos_trechos(disco):
    disco(final=[(0.0, 30.0), (50.0, 100.0)])
    assert _resumo(_nota()) == ("final", True, 35.0, None)
    disco(final=[(10.0, 30.0), (50.0, 100.0)])
    assert _resumo(_nota()) == (None, None, None, "video_desconhecido")


def test_sem_video_ou_com_o_bruto_sem_registro_nao_se_supoe(disco):
    disco()
    assert _resumo(_nota()) == (None, None, None, "video_desconhecido")
    disco(bruto=[(0.0, 100.0)], com_registro=False, final=DA_NOTA)
    assert _resumo(_nota()) == (None, None, None, "video_desconhecido")


def test_nota_de_antes_de_guardar_os_trechos_diz_que_e_antiga(disco):
    disco(bruto=[(0.0, 100.0)])
    assert _resumo(_nota(trechos=[]))[2:] == (None, "nota_antiga")
