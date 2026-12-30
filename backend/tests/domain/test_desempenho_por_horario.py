"""RN-86: o desempenho por dia e hora, sem banco nem rede."""

from __future__ import annotations

from datetime import datetime, timedelta

from app.domain.publicacao.desempenho_por_horario import (
    MINIMO_DE_DIAS,
    Situacao,
    VideoNoHorario,
    ler_desempenho,
    meio_do_dia,
)
from app.domain.publicacao.frente_ao_canal import TipoDeVideo, VideoMedido

SEGUNDA = datetime(2026, 9, 7)


def _video(dia: int, hora: int, views: float, minuto: int = 0) -> VideoNoHorario:
    no_ar = SEGUNDA + timedelta(days=dia, hours=hora, minutes=minuto)
    return VideoNoHorario(
        VideoMedido(TipoDeVideo.CORTE, 600, no_ar.date(), int(views), 40.0), no_ar
    )


def _base(views: int = 100, antes_de: int = 0) -> list[VideoMedido]:
    """Vinte vídeos anteriores: o normal da época, fora da leitura."""
    return [_video(antes_de - 1 - d, 3, views).medido for d in range(20)]


def _ler(videos, base=None):
    canal = [v.medido for v in videos]
    return ler_desempenho(videos, [*(_base() if base is None else base), *canal])


def _hora(leitura, hora):
    return next(f for f in leitura.horas if f.inicio <= hora < f.fim).resultado


def _duas_faixas(dias=20, meio_dia=80, noite=120):
    # O ruído é o mesmo nas duas; o canal fica parado, para a conta ser só a da hora.
    return [_video(d, h, v + d % 5) for d in range(dias) for h, v in ((12, meio_dia), (18, noite))]


def test_faixa_melhor_fica_acima_e_a_pior_abaixo_com_a_incerteza_junto():
    leitura = _ler(_duas_faixas())
    noite, meio_dia = _hora(leitura, 18), _hora(leitura, 12)
    assert (noite.situacao, meio_dia.situacao) == (Situacao.ACIMA, Situacao.ABAIXO)
    assert (noite.videos, noite.dias) == (20, 20)
    assert 0 < noite.minimo <= noite.diferenca <= noite.maximo
    assert meio_dia.minimo <= meio_dia.diferenca <= meio_dia.maximo < 0


def test_hora_nunca_usada_e_sem_dado_e_nunca_ruim():
    manha = _hora(_ler(_duas_faixas()), 9)
    assert (manha.situacao, manha.videos, manha.diferenca) == (Situacao.SEM_DADO, 0, None)


def test_amostra_pequena_nao_conclui_nem_mostra_numero():
    leitura = _ler(_duas_faixas(dias=MINIMO_DE_DIAS - 1, meio_dia=10, noite=1000))
    usadas = [f.resultado for f in leitura.horas if f.resultado.videos]
    assert {r.situacao for r in usadas} == {Situacao.POUCOS_DADOS}
    assert all(r.diferenca is None for r in usadas)


def test_canal_sem_historico_nao_tem_leitura():
    leitura = ler_desempenho([], [])
    assert leitura.videos == 0
    assert {f.resultado.situacao for f in leitura.horas} == {Situacao.SEM_DADO}
    novos = _duas_faixas(dias=5)
    leitura = ler_desempenho(novos, [v.medido for v in novos])
    assert (leitura.videos, leitura.sem_base) == (0, 10)


def test_quatro_videos_do_mesmo_bloco_contam_como_um_dia():
    dias = MINIMO_DE_DIAS - 1
    videos = [_video(d, 18, 300, minuto=m) for d in range(dias) for m in (0, 15, 30, 45)]
    noite = _hora(_ler(videos), 18)
    assert (noite.situacao, noite.videos, noite.dias) == (Situacao.POUCOS_DADOS, 28, 7)


def test_um_video_que_estourou_nao_faz_a_hora_parecer_boa():
    videos = [_video(d, h, 100 + d % 5) for d in range(20) for h in (12, 18)]
    videos[1] = _video(0, 18, 1_000_000)
    assert _hora(_ler(videos), 18).situacao is Situacao.SEM_DIFERENCA


def test_canal_que_cresce_nao_faz_toda_hora_parecer_boa():
    videos = [_video(d, h, 100 * 1.02**d) for d in range(100) for h in (12, 18)]
    leitura = _ler(videos)
    assert _hora(leitura, 12).situacao is Situacao.SEM_DIFERENCA
    assert _hora(leitura, 18).situacao is Situacao.SEM_DIFERENCA


def test_hora_usada_so_quando_o_canal_era_grande_nao_ganha_por_isso():
    pequeno = [_video(d, 12, 100 + d % 5) for d in range(100)]
    grande = [_video(300 + d, 18, 10_000 + d % 5) for d in range(100)]
    base = [*_base(100), *_base(10_000, antes_de=300)]
    leitura = _ler([*pequeno, *grande], base)
    assert _hora(leitura, 18).situacao is not Situacao.ACIMA


def test_com_poucos_videos_as_horas_vizinhas_se_juntam():
    # Doze dias espalhados em quatro horas: três por hora não bastam, doze juntos sim.
    videos = [_video(d, 16 + d % 4, 100 + d % 5) for d in range(12)]
    leitura = _ler(videos)
    assert [f.fim - f.inicio for f in leitura.horas] == [4] * 6
    assert _hora(leitura, 16).dias == 12


def test_com_muitos_videos_a_faixa_e_de_uma_hora():
    assert len(_ler(_duas_faixas()).horas) == 24


def test_dias_da_semana_separados_so_quando_ha_amostra():
    poucas_semanas = _ler([_video(d, 18, 100 + d % 5) for d in range(28)])
    assert [g.dias_da_semana for g in poucas_semanas.dias] == [(0, 1, 2, 3, 4), (5, 6)]
    muitas_semanas = _ler([_video(d, 18, 100 + d % 5) for d in range(70)])
    assert [g.dias_da_semana for g in muitas_semanas.dias] == [(d,) for d in range(7)]


def test_dias_so_se_separam_quando_da_para_julgar_os_sete():
    # Oito de cada dia passam do mínimo, mas comparar sete de uma vez pede mais.
    leitura = _ler([_video(d, 18, 100 + d % 5) for d in range(56)])
    assert [g.dias_da_semana for g in leitura.dias] == [(0, 1, 2, 3, 4), (5, 6)]
    assert {g.resultado.situacao for g in leitura.dias} == {Situacao.SEM_DIFERENCA}


def test_dia_da_semana_melhor_aparece():
    videos = [_video(d, 18, (200 if d % 7 == 6 else 100) + d % 5) for d in range(84)]
    dias = {g.dias_da_semana: g.resultado for g in _ler(videos).dias}
    assert dias[(6,)].situacao is Situacao.ACIMA
    assert dias[(2,)].situacao is not Situacao.ACIMA


def test_o_acaso_quase_nunca_vira_conclusao():
    """Views sorteadas sem relação com a hora: em 60 canais, poucos podem concluir algo."""
    from random import Random

    enganos = 0
    for semente in range(60):
        sorteio = Random(semente)
        videos = [
            _video(d, h, sorteio.lognormvariate(6, 1)) for d in range(40) for h in (12, 15, 18, 21)
        ]
        leitura = _ler(videos, _base(400))
        enganos += any(
            f.resultado.situacao in (Situacao.ACIMA, Situacao.ABAIXO) for f in leitura.horas
        )
    assert enganos <= 6


def _canais_que_concluem_por_acaso(videos_do_dia, canais: int, dias: int) -> int:
    """Quantos canais concluem algo com views sorteadas sem relação com a hora nem com o dia."""
    from random import Random

    enganos = 0
    for semente in range(canais):
        sorteio = Random(semente)
        leitura = _ler([v for d in range(dias) for v in videos_do_dia(sorteio, d)], _base(400))
        faixas = [f.resultado for f in leitura.horas] + [g.resultado for g in leitura.dias]
        enganos += any(r.situacao in (Situacao.ACIMA, Situacao.ABAIXO) for r in faixas)
    return enganos


def test_varios_videos_por_bloco_nao_fazem_o_acaso_concluir():
    """O ritmo de fábrica: com número par no bloco, a média dos dois do meio puxava para cima."""

    def dois_blocos_de_quatro(sorteio, dia):
        return [
            _video(dia, h, sorteio.lognormvariate(6, 1), minuto=m)
            for h in (12, 18)
            for m in (0, 15, 30, 45)
        ]

    assert _canais_que_concluem_por_acaso(dois_blocos_de_quatro, canais=30, dias=200) <= 3


def test_o_meio_de_um_bloco_par_nao_e_puxado_pela_cauda():
    assert meio_do_dia([100, 400]) == 200
    assert meio_do_dia([1, 100, 400, 10_000]) == 200
    assert meio_do_dia([900, 100, 300]) == 300


def test_videos_que_sobem_e_caem_juntos_nao_valem_por_varios():
    """Quatro cortes da mesma live com as mesmas views são uma prova só, e não quatro."""

    def blocos_iguais(sorteio, dia):
        videos = []
        for h in (12, 18):
            views = sorteio.lognormvariate(6, 1)
            videos += [_video(dia, h, views, minuto=m) for m in (0, 15, 30, 45)]
        return videos

    assert _canais_que_concluem_por_acaso(blocos_iguais, canais=60, dias=30) <= 6


def test_a_faixa_larga_diz_em_que_horas_houve_video():
    videos = [_video(d, 16 + 2 * (d % 2), 100 + d % 5) for d in range(12)]
    faixa = next(f for f in _ler(videos).horas if f.inicio == 16)
    assert (faixa.fim, faixa.horas_usadas) == (20, (16, 18))


def test_o_conjunto_conta_um_valor_por_dia_como_a_faixa():
    # O bloco de quatro teria a maioria dos vídeos, e o conjunto viraria ele mesmo.
    videos = [_video(d, 12, 100 + d % 5) for d in range(20)]
    videos += [_video(d, 18, 200 + d % 5, minuto=15 * m) for d in range(20) for m in range(4)]
    leitura = _ler(videos)
    situacoes = (_hora(leitura, 12).situacao, _hora(leitura, 18).situacao)
    assert situacoes == (Situacao.ABAIXO, Situacao.ACIMA)


def test_maioria_dos_dias_sem_view_nao_divide_por_zero():
    # Mais da metade dos vídeos foi vista, mas na maioria dos dias ninguém viu nada.
    videos = [_video(d, 18, 0) for d in range(12)]
    videos += [_video(12 + d, 18, 100, minuto=m) for d in range(8) for m in (0, 15, 30, 45)]
    assert _hora(_ler(videos), 18).situacao is Situacao.POUCOS_DADOS


def test_ninguem_viu_nada_nao_divide_por_zero():
    leitura = _ler([_video(d, 18, 0) for d in range(20)])
    assert (leitura.videos, leitura.sem_base) == (0, 20)
