"""RN-69: a conta de tempos do vídeo montado, a legenda no lugar novo e a webcam de cada live."""

import pytest
from app.domain.compartilhado.erros import PedidoInvalido
from app.domain.passagem.montagem import ItemDaMontagem
from app.domain.passagem.video_montado import (
    VideoMontado,
    duracao_no_video,
    recusar_se_montado,
)
from app.domain.projeto.trecho_da_live import recortar_medida, recortar_transcricao


def _item(id_: str, inicio: float, fim: float, **mais) -> ItemDaMontagem:
    return ItemDaMontagem(id_, "v" * 11, "u", "Live", "", inicio, fim, "fala", **mais)


@pytest.mark.parametrize(
    ("inicio", "fim", "duracao"),
    [(10, 20, 10.0), (0.04, 1.0, 1.0), (1.0, 1.31, 0.4), (3, 3.3, 0.3)],
)
def test_arredonda_para_cima_ate_o_decimo(inicio, fim, duracao):
    """Um décimo são 3 quadros e 100 ms exatos: nada sobra para acumular, nem se corta fala."""
    assert duracao_no_video(inicio, fim) == duracao


def test_cada_passagem_comeca_onde_a_anterior_acabou():
    video = VideoMontado("t", "Tema", [_item("a", 0, 1.31), _item("b", 5, 7)])
    assert video.inicios == [0.0, 1.4]
    assert video.duracao_seg == 3.4


def test_vai_e_volta_do_banco():
    item = _item("a", 0, 1, pergunta="Por quê?", sincronia={"caixa": [0, 0, 2, 2], "degraus": []})
    video = VideoMontado("t", "Tema", [item], sem_correcao=["a"])
    assert VideoMontado.do_json(video.para_json()) == video


def test_o_mesmo_video_e_o_dos_mesmos_pedacos_na_mesma_ordem():
    a, b = _item("a", 0, 1), _item("b", 5, 7)
    video = VideoMontado("t", "Tema", [a, b])
    assert video.e_de("t", [_item("outro id", 0, 1, pergunta="nova"), b])
    assert not video.e_de("t", [b, a])
    assert not video.e_de("outro tema", [a, b])


def test_recusa_so_o_projeto_montado():
    recusar_se_montado(None)
    with pytest.raises(PedidoInvalido, match="montado com passagens"):
        recusar_se_montado("{}")


def test_a_legenda_vai_para_o_tempo_novo_palavra_por_palavra():
    linha = {
        "start": 9.0,
        "end": 12.0,
        "texto": "antes dentro também",
        "speaker": "S1",
        "palavras": [
            {"texto": "antes", "inicio_seg": 9.0},
            {"texto": "dentro", "inicio_seg": 10.5, "fim_seg": 11.0},
            {"texto": "também", "inicio_seg": 11.0},
        ],
    }
    assert recortar_transcricao([linha], 10.0, 11.5, comeca_em=100.0) == [
        {
            "start": 100.5,
            "end": 101.5,
            "texto": "dentro também",
            "palavras": [
                {"texto": "dentro", "inicio_seg": 100.5, "fim_seg": 101.0},
                {"texto": "também", "inicio_seg": 101.0},
            ],
        }
    ]


def test_a_linha_antiga_sem_palavras_se_reparte():
    linhas = [
        {"start": 0.0, "end": 4.0, "texto": "um dois três quatro"},
        {"start": 50.0, "end": 51.0, "texto": "longe"},
    ]
    assert recortar_transcricao(linhas, 2.0, 10.0, comeca_em=0.0) == [
        {"start": 0.0, "end": 2.0, "texto": "três quatro"}
    ]


def _medida(degraus, *, conclusiva=True) -> dict:
    return {
        "versao": 2,
        "camadas": {
            "webcam": {"caixa": [1, 2, 4, 6], "conclusiva": conclusiva, "degraus": degraus}
        },
    }


def test_da_medida_da_live_fica_so_o_que_toca_a_passagem():
    antes = {"inicio_seg": 0.0, "fim_seg": 100.0, "atraso_ms": 300}
    depois = {"inicio_seg": 110.0, "fim_seg": 900.0, "atraso_ms": -700}
    longe = {"inicio_seg": 950.0, "fim_seg": 990.0, "atraso_ms": 500}
    assert recortar_medida(_medida([antes, depois, longe]), 90.0, 120.0) == {
        "caixa": [1, 2, 4, 6],
        "degraus": [
            {"inicio_seg": 90.0, "fim_seg": 100.0, "atraso_ms": 300},
            {"inicio_seg": 110.0, "fim_seg": 120.0, "atraso_ms": -700},
        ],
    }


def test_a_medida_sem_sinal_nao_corrige_nada():
    degrau = {"inicio_seg": 0.0, "fim_seg": 100.0, "atraso_ms": 300}
    assert recortar_medida(_medida([degrau], conclusiva=False), 0, 10)["degraus"] == []


def test_medida_de_outro_formato_e_como_nao_ter_medida():
    assert recortar_medida({"versao": 1}, 0, 10) is None
