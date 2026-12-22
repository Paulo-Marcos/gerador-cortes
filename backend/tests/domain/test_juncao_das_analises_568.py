"""RN-53: quando o corte de uma IA e o da outra viram um só (#568)."""

import json

import pytest
from app.domain.corte.juncao_das_analises import (
    Proposta,
    aceita_o_modelo,
    casar,
    em_ordem,
    foi_mexido,
    tratam_do_mesmo_trecho,
    unir,
)

MIN = 60.0


def _claude(inicio_min: float, fim_min: float) -> Proposta:
    return Proposta("claude", inicio_min * MIN, fim_min * MIN)


def _gemini(inicio_min: float, fim_min: float) -> Proposta:
    return Proposta("gemini", inicio_min * MIN, fim_min * MIN)


@pytest.mark.parametrize(
    ("claude", "gemini", "junta"),
    [
        pytest.param((10, 20), (12, 17), True, id="total: um dentro do outro"),
        pytest.param((10, 20), (10, 20), True, id="total: iguais"),
        pytest.param((10, 20), (15, 25), True, id="parcial: metade"),
        pytest.param((10, 20), (17, 27), True, id="parcial: no limiar de 30%"),
        pytest.param((10, 20), (17.1, 27.1), False, id="parcial: logo abaixo do limiar"),
        pytest.param((10, 20), (19.9, 30), False, id="encosta por 6 segundos"),
        pytest.param((10, 20), (20, 30), False, id="so se tocam"),
        pytest.param((10, 20), (25, 30), False, id="sem sobreposicao"),
        pytest.param((10, 20), (15, 15), False, id="corte sem duracao"),
        pytest.param((10, 20), (15, 0), False, id="corte sem fim"),
    ],
)
def test_o_limiar_e_30_por_cento_do_menor_nas_duas_ordens(claude, gemini, junta):
    a, b = _claude(*claude), _gemini(*gemini)
    assert tratam_do_mesmo_trecho(a, b) is junta
    assert tratam_do_mesmo_trecho(b, a) is junta


@pytest.mark.parametrize(
    ("origem", "modelo", "aceita"),
    [
        ("claude", "gemini", True),
        ("gemini", "claude", True),
        ("claude", "claude", False),
        ("gemini", "gemini", False),
        ("claude+gemini", "claude", False),
        ("claude+gemini", "gemini", False),
        ("manual", "gemini", False),
        (None, "gemini", False),
    ],
)
def test_so_se_junta_ao_corte_da_outra_ia(origem, modelo, aceita):
    assert aceita_o_modelo(origem, modelo) is aceita


def test_o_corte_juntado_e_a_uniao_dos_dois():
    assert unir(_claude(10, 20), _gemini(15, 25)) == (10 * MIN, 25 * MIN)
    assert unir(_claude(10, 20), _gemini(12, 17)) == (10 * MIN, 20 * MIN)


def test_corte_que_cruza_dois_entra_so_no_de_maior_sobreposicao():
    """O longo do Gemini liga dois do Claude; em cadeia, viraria um corte de 20 min."""
    existentes = [_claude(0, 8), _claude(8, 20)]
    assert casar([_gemini(4, 15)], existentes) == {0: 1}


def test_dois_novos_sobre_o_mesmo_corte_so_um_entra():
    assert casar([_gemini(0, 5), _gemini(5, 12)], [_claude(0, 12)]) == {1: 0}


def test_cadeia_de_sobreposicoes_nunca_passa_de_dois_cortes_por_uniao():
    """Cada um cobre metade do seguinte, a live inteira: ninguém recebe mais de um."""
    claude = [_claude(i * 10, i * 10 + 10) for i in range(5)]
    gemini = [_gemini(i * 10 + 5, i * 10 + 15) for i in range(5)]
    pares = casar(gemini, claude)
    assert len(pares) == 5
    assert len(set(pares.values())) == 5
    for novo, existente in pares.items():
        inicio, fim = unir(gemini[novo], claude[existente])
        assert fim - inicio == 15 * MIN


def test_as_sugestoes_saem_na_mesma_ordem_qualquer_que_seja_a_primeira():
    a, b = _claude(10, 20), _gemini(12, 17)
    assert em_ordem(a, b) == em_ordem(b, a) == [a, b]


# ── quem o operador já mexeu ────────────────────────────────────────────────

_TRECHO = {"inicio_seg": 700.0, "fim_seg": 710.0, "origem": "claude"}
_DA_RODADA = {
    "inicio_seg": 800.0,
    "fim_seg": 820.0,
    "origem": "claude",
    "rodada": 1,
    "borda_da_rodada": [800.0, 820.0],
}
_PROPOSTA = {
    "titulo_proposto": "A tese",
    "inicio_hms": "00:00:00",
    "inicio_seg": 600.0,
    "fim_seg": 1200.0,
    "desvios": json.dumps([_TRECHO]),
}
_PADROES = {
    "id": None,
    "titulo_proposto": "",
    "inicio_seg": 0.0,
    "fim_seg": 0.0,
    "desvios": "[]",
    "status": "proposto",
    "is_fire": 0,
    "coluna_do_futuro": "",
}


def _corte(**extra) -> dict:
    return {**_PROPOSTA, "id": "c1", "status": "proposto", "is_fire": 0, **extra}


def _com_rodada(trechos: list[dict], total: int = 2, **extra) -> dict:
    log = json.dumps([{"total_apos": total}])
    return _corte(desvios=json.dumps(trechos), trechos_geracoes_log=log, **extra)


@pytest.mark.parametrize(
    "corte",
    [
        pytest.param(_corte(), id="como nasceu"),
        pytest.param(_com_rodada([_TRECHO, _DA_RODADA]), id="com os trechos da IA"),
        pytest.param(
            _com_rodada(
                [_TRECHO, _DA_RODADA],
                desvios_riscados=json.dumps([{**_DA_RODADA, "recusa": "citação não confere"}]),
            ),
            id="com citacao que o app recusou",
        ),
        pytest.param(
            _corte(alertas_conferir=json.dumps([{"conferido": False}])), id="alerta pendente"
        ),
        pytest.param(_corte(inicio_hms=""), id="IA que nao mandou o HMS"),
        pytest.param(_corte(coluna_do_futuro=None), id="coluna nova ainda sem valor"),
    ],
)
def test_o_que_a_propria_analise_grava_nao_conta_como_edicao(corte):
    assert foi_mexido(corte, _PROPOSTA, _PADROES) is False


@pytest.mark.parametrize(
    "corte",
    [
        pytest.param(_corte(status="aprovado"), id="aprovado"),
        pytest.param(_corte(status="processado"), id="renderizado"),
        pytest.param(_corte(is_fire=1), id="fire"),
        pytest.param(_corte(titulo_proposto="Outro"), id="titulo"),
        pytest.param(_corte(inicio_seg=601.0), id="borda"),
        pytest.param(_corte(inicio_hms="00:10:01"), id="borda em HMS"),
        pytest.param(_corte(coluna_do_futuro="x"), id="coluna nova"),
        pytest.param(
            _corte(desvios=json.dumps([_TRECHO, {"inicio_seg": 1, "fim_seg": 2}])),
            id="trecho marcado a mao",
        ),
        pytest.param(
            _corte(desvios=json.dumps([{**_TRECHO, "fim_seg": 715.0}])), id="trecho da analise"
        ),
        pytest.param(_corte(desvios="[]"), id="trecho apagado"),
        pytest.param(
            _com_rodada([_TRECHO, {**_DA_RODADA, "fim_seg": 830.0}]), id="trecho da rodada"
        ),
        pytest.param(
            _corte(desvios_riscados=json.dumps([_DA_RODADA])), id="trecho riscado pelo operador"
        ),
        pytest.param(
            _corte(alertas_conferir=json.dumps([{"conferido": True}])), id="alerta conferido"
        ),
    ],
)
def test_qualquer_mao_do_operador_protege_o_corte(corte):
    assert foi_mexido(corte, _PROPOSTA, _PADROES) is True
