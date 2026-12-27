"""RN-81: as bordas dos trechos em quadros inteiros da live, só a conta."""

import random
from fractions import Fraction

import pytest
from app.domain.corte.ancora_da_regiao import levar_ao_novo_bruto
from app.domain.corte.quadros_inteiros import (
    GradeDeQuadros,
    ajustar_aos_quadros,
    pedir_sem_o_quadro_seguinte,
    tem_quadro_previsivel,
)
from app.domain.short.janela_na_live import levar_ao_novo_bruto as levar_o_short
from app.infrastructure.grade_de_quadros import QuadroImprevisivel, montar_grade

TAXAS = [
    Fraction(24),
    Fraction(25),
    Fraction(30000, 1001),
    Fraction(30),
    Fraction(60000, 1001),
    Fraction(60),
]
UM_MS = 0.0011


def _soma(trechos):
    return sum(fim - ini for ini, fim in trechos)


def _sortear(rnd, passo):
    """Trechos de 0,1 a 3 s: colados, com vão menor que um quadro, ou longe um do outro."""
    agora, trechos = round(rnd.uniform(0, 9000), 2), []
    for _ in range(rnd.randint(1, 120)):
        ini = round(agora + rnd.choice([0, 0.004, 0.02, 0.5, 3]), 3)
        agora = round(ini + max(0.101, round(rnd.uniform(0.1, 3) / passo) * passo), 3)
        trechos.append((ini, agora))
    if rnd.random() < 0.3:  # blocos fora da ordem da live
        rnd.shuffle(trechos)
    return trechos


@pytest.mark.parametrize("taxa", TAXAS, ids=lambda t: f"{float(t):.2f}")
def test_nada_some_repete_ou_inverte_e_a_soma_nao_se_afasta(taxa):
    rnd = random.Random(81)
    grade = GradeDeQuadros(taxa, 0.021)
    for passo in (0.001, 0.05, 0.1):
        for _ in range(60):
            trechos = _sortear(rnd, passo)
            ajustados = ajustar_aos_quadros(trechos, grade)

            assert len(ajustados) == len(trechos)
            assert all(fim > ini for ini, fim in ajustados)
            na_live = [ajustados[trechos.index(t)] for t in sorted(trechos)]
            pares = list(zip(na_live, na_live[1:], strict=False))
            assert all(antes[1] <= depois[0] for antes, depois in pares)
            for antes, depois in zip(sorted(trechos), sorted(trechos)[1:], strict=False):
                if antes[1] == depois[0]:  # colados seguem colados
                    a, b = trechos.index(antes), trechos.index(depois)
                    assert ajustados[a][1] == ajustados[b][0]
            for n in range(1, len(trechos) + 1):
                desvio = abs(_soma(ajustados[:n]) - _soma(trechos[:n]))
                assert desvio <= 2 / float(taxa)


def test_borda_e_o_comeco_de_um_quadro_a_partir_da_fase_da_imagem():
    grade = GradeDeQuadros(Fraction(30), 0.021)
    for ini, fim in ajustar_aos_quadros([(1.013, 3.4), (5.227, 7.5)], grade):
        for borda in (ini, fim):
            quadro = round((borda - 0.021) * 30)
            assert 0 <= 0.021 + quadro / 30 - borda < UM_MS


def test_borda_que_sempre_cai_no_meio_do_quadro_nao_acumula():
    # 0,05 s é um quadro e meio a 30 fps: arredondar cada borda sozinha perdia meio por trecho.
    trechos = [(n * 3 + 0.05, n * 3 + 2.0) for n in range(116)]
    ajustados = ajustar_aos_quadros(trechos, GradeDeQuadros(Fraction(30)))
    # Meio quadro, mais o arredondamento do registro (até meio milissegundo por trecho).
    assert abs(_soma(ajustados) - _soma(trechos)) < 0.017 + 116 * 0.0005


def test_o_ultimo_trecho_para_no_ultimo_quadro_da_live():
    grade = GradeDeQuadros(Fraction(30), 0.0, duracao_seg=100.02)
    assert ajustar_aos_quadros([(90.0, 100.02)], grade) == [(90.0, 100.0)]
    # A duração gravada no projeto pode passar da do arquivo.
    assert ajustar_aos_quadros([(90.0, 101.5)], grade) == [(90.0, 100.0)]


def test_trecho_menor_que_um_quadro_nao_some():
    grade = GradeDeQuadros(Fraction(30))
    assert ajustar_aos_quadros([(10.001, 10.002)], grade) == [(10.0, 10.033)]


def test_trecho_todo_depois_do_fim_do_arquivo_fica_como_esta():
    grade = GradeDeQuadros(Fraction(30), 0.0, duracao_seg=100.0)
    assert ajustar_aos_quadros([(101.0, 102.0)], grade) == [(101.0, 102.0)]


def test_ajustar_de_novo_nao_muda_nada():
    grade = GradeDeQuadros(Fraction(30000, 1001), 0.021)
    trechos = _sortear(random.Random(3), 0.001)
    uma_vez = ajustar_aos_quadros(trechos, grade)
    assert ajustar_aos_quadros(trechos, grade) == uma_vez


def test_o_ffmpeg_recebe_um_milissegundo_a_menos_no_fim():
    assert pedir_sem_o_quadro_seguinte([(1.0, 2.0)]) == [(1.0, 1.999)]


def test_a_taxa_que_varia_demais_nao_tem_quadro_previsivel():
    assert tem_quadro_previsivel(Fraction(30), Fraction(2960, 100))
    assert not tem_quadro_previsivel(Fraction(60), Fraction(33))
    assert not tem_quadro_previsivel(Fraction(1000), Fraction(1000))
    assert not tem_quadro_previsivel(Fraction(30), Fraction(0))


def test_a_grade_sai_do_que_o_arquivo_declara():
    lida = montar_grade(
        '{"streams": [{"r_frame_rate": "30000/1001", "avg_frame_rate": "30000/1001",'
        ' "start_time": "0.000000"}], "format": {"start_time": "-0.021000", "duration": "50.02"}}'
    )
    assert lida == GradeDeQuadros(Fraction(30000, 1001), 0.021, 50.02)


@pytest.mark.parametrize(
    "resposta",
    [
        "",
        "{}",
        '{"streams": [], "format": {}}',
        '{"streams": [{"r_frame_rate": "0/0", "avg_frame_rate": "0/0"}], "format": {}}',
        '{"streams": [{"r_frame_rate": "60/1", "avg_frame_rate": "33/1"}], "format": {}}',
    ],
)
def test_sem_taxa_confiavel_nao_ha_grade(resposta):
    with pytest.raises(QuadroImprevisivel):
        montar_grade(resposta)


# ─── A região que encostava na emenda (RN-72) ───────────────────────────────


def _regiao(inicio, fim, **config):
    return {"inicio": inicio, "fim": fim, "modo": "compartilhada", **config}


def _tempos(regioes):
    return [(r["inicio"], r["fim"]) for r in regioes]


ANTES = [(100.013, 110.007), (120.013, 130.007)]
DEPOIS = ajustar_aos_quadros(ANTES, GradeDeQuadros(Fraction(30), 0.021))


def test_as_regioes_continuam_encostadas_na_emenda():
    # Sem isto sobrava um quadro com o layout do corte entre uma região e a outra.
    regioes = [_regiao(0.0, 9.994), _regiao(9.994, 19.988, modo="full")]
    levadas = levar_ao_novo_bruto(regioes, [], ANTES, DEPOIS)
    emenda, fim = round(_soma(DEPOIS[:1]), 3), round(_soma(DEPOIS), 3)
    assert _tempos(levadas.regioes) == [(0.0, emenda), (emenda, fim)]
    assert not levadas.sumiram and not levadas.encolheram

    # E de novo na geração seguinte, que parte dos trechos já ajustados.
    voltou = levar_ao_novo_bruto(levadas.regioes, levadas.ancoradas, DEPOIS, ANTES)
    outra = levar_ao_novo_bruto(voltou.regioes, voltou.ancoradas, ANTES, DEPOIS)
    assert _tempos(outra.regioes) == [(0.0, emenda), (emenda, fim)]


def test_a_regiao_vizinha_que_ja_cobre_o_vao_nao_ganha_sobreposicao():
    regioes = [_regiao(0.0, 9.97), _regiao(9.97, 19.988, modo="full")]
    levadas = levar_ao_novo_bruto(regioes, [], ANTES, DEPOIS)
    tempos = _tempos(levadas.regioes)
    assert all(a[1] <= b[0] for a, b in zip(tempos, tempos[1:], strict=False)), tempos


def test_a_regiao_longe_da_emenda_nao_se_estica():
    levadas = levar_ao_novo_bruto([_regiao(2.0, 8.0)], [], ANTES, DEPOIS)
    (ini, fim), *_ = _tempos(levadas.regioes)
    assert fim - ini == pytest.approx(6.0, abs=0.002)


TROCADOS = [(200.02, 210.02), (100.05, 130.0)]
TROCADOS_NO_QUADRO = ajustar_aos_quadros(TROCADOS, GradeDeQuadros(Fraction(30)))


def test_a_regiao_que_cruza_a_troca_de_bloco_segue_uma_so():
    levadas = levar_ao_novo_bruto([_regiao(5.0, 20.0)], [], TROCADOS, TROCADOS_NO_QUADRO)
    assert len(levadas.regioes) == 1
    assert _tempos(levadas.regioes)[0] == pytest.approx((5.0, 20.0), abs=0.05)


def test_o_short_que_cruza_a_troca_de_bloco_nao_vira_colagem():
    levada = levar_o_short([(5.0, 20.0)], [], TROCADOS, TROCADOS_NO_QUADRO)
    assert len(levada.janelas) == 1
    assert levada.janelas[0] == pytest.approx((5.0, 20.0), abs=0.05)


def test_regioes_e_shorts_sobre_blocos_trocados_nunca_se_partem():
    rnd = random.Random(765)
    for _ in range(500):
        corte = round(rnd.uniform(5, 20), 3)
        antes = [(200 + rnd.random(), 200 + corte), (100 + rnd.random(), 130 + rnd.random())]
        antes = [(round(i, 3), round(f, 3)) for i, f in antes]
        depois = ajustar_aos_quadros(antes, GradeDeQuadros(rnd.choice(TAXAS), 0.021))
        emenda = _soma(antes[:1])
        janela = (round(emenda - rnd.uniform(1, 3), 2), round(emenda + rnd.uniform(1, 9), 2))
        assert len(levar_o_short([janela], [], antes, depois).janelas) == 1
        assert len(levar_ao_novo_bruto([_regiao(*janela)], [], antes, depois).regioes) == 1


def test_regiao_gravada_com_uma_casa_nao_avisa_que_encolheu():
    # Ela passa 7 ms da emenda, que é o arredondamento da tela, e não um pedaço do vizinho.
    antes = [(100.013, 109.976), (120.013, 140.0)]
    depois = ajustar_aos_quadros(antes, GradeDeQuadros(Fraction(30), 0.021))
    levadas = levar_ao_novo_bruto([_regiao(2.0, 9.97)], [], antes, depois)
    assert not levadas.encolheram and not levadas.sumiram


def test_regiao_que_perde_conteudo_de_verdade_ainda_avisa():
    antes = [(100.013, 109.976), (120.013, 140.0)]
    levadas = levar_ao_novo_bruto([_regiao(2.0, 9.97)], [], antes, [(100.0, 106.0)])
    assert levadas.encolheram == 1
