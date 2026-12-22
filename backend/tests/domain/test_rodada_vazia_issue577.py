"""Issue #577: de quem foram as rodadas vazias seguidas do corte (RN-50)."""

import pytest
from app.domain.corte.rodada_vazia import DURACAO_MINIMA_DO_AVISO_SEG, provedores_sem_trechos

LONGO = DURACAO_MINIMA_DO_AVISO_SEG + 1


def _rodada(provedor: str | None = "gemini", *, vazia: bool = True) -> dict:
    return {"rodada": 1, "provedor": provedor, "vazia": vazia}


def test_a_ultima_rodada_vazia_diz_quem_a_fez():
    assert provedores_sem_trechos([_rodada("gemini")], LONGO) == ["gemini"]


def test_so_avisa_acima_de_cinco_minutos():
    assert DURACAO_MINIMA_DO_AVISO_SEG == 300
    assert provedores_sem_trechos([_rodada()], 300) == []
    assert provedores_sem_trechos([_rodada()], 300.5) == ["gemini"]


def test_rodada_com_trechos_encerra_o_aviso():
    log = [_rodada("gemini"), _rodada("claude", vazia=False)]
    assert provedores_sem_trechos(log, LONGO) == []


def test_os_dois_vazios_em_seguida_aparecem_uma_vez_cada():
    log = [_rodada("gemini"), _rodada("gemini"), _rodada("claude")]
    assert provedores_sem_trechos(log, LONGO) == ["claude", "gemini"]


def test_so_conta_a_sequencia_depois_da_ultima_rodada_com_trechos():
    log = [_rodada("claude"), _rodada("claude", vazia=False), _rodada("gemini")]
    assert provedores_sem_trechos(log, LONGO) == ["gemini"]


@pytest.mark.parametrize(
    "log",
    [
        [],
        # Rodada gravada antes da marca: não se sabe se a IA voltou vazia ou repetiu.
        [{"rodada": 3, "adicionados": 0, "recusados": 0, "total_apos": 0}],
        [_rodada(None)],
        ["lixo"],
    ],
)
def test_log_sem_a_marca_nao_avisa(log):
    assert provedores_sem_trechos(log, LONGO) == []
