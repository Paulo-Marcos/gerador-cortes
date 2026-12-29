"""RN-84: a fila que passa da meta publica mais por dia, e volta ao normal sozinha.

O pedido: "quando tiver muito corte, começar a adicionar mais postagens no dia,
até regularizar a quantidade". O que se guarda é a forma disso: o menor ritmo que
resolve, os próximos dias antes do fim da fila, horas extras na janela do público
e longe da outra fila do TikTok, e o que já está marcado parado no lugar.
"""

from __future__ import annotations

import doctest
from collections import Counter
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
from app.domain.publicacao import ritmo_da_fila as modulo
from app.domain.publicacao.escalonamento import (
    PADRAO_DO_PUBLICO,
    PADRAO_POR_DESTINO,
    EscalonamentoInvalido,
    ParametrosDoDestino,
    RitmoDaFila,
    escalonar,
    validar_ritmo_da_fila,
)
from app.domain.publicacao.ritmo_da_fila import (
    DISTANCIA_ENTRE_FILAS,
    FilaVizinha,
    cabe_na_meta,
    distribuir_fila_grande,
    ritmo_normal,
    ritmo_para,
)

FUSO = timezone(timedelta(hours=-3))
SEGUNDA_10H = datetime(2030, 1, 7, 10, 0, tzinfo=FUSO)
TIKTOK = PADRAO_POR_DESTINO["tiktok"]
# Escrito por extenso: o ritmo normal dos longos pode mudar, e a regra não.
LONGOS = ParametrosDoDestino(("12:00", "18:00"), 4, 8, 15, fila=RitmoDaFila(5, 12, 60))
HORIZONTAL = PADRAO_POR_DESTINO["tiktok_horizontal"]


def _agendados(quantos: int, parametros=TIKTOK) -> list[datetime]:
    """Uma fila já marcada no ritmo normal, a partir de segunda."""
    return _horas(escalonar(quantos, parametros, agora=SEGUNDA_10H))


def _horas(vagas) -> list[datetime]:
    return [v.agendamento.quando for v in vagas if v.agendamento]


def _distribuir(quantidade, parametros=TIKTOK, *, agora=SEGUNDA_10H, ocupados=(), **k):
    k.setdefault("horizonte_dias", 10)
    return distribuir_fila_grande(
        quantidade, parametros, PADRAO_DO_PUBLICO, agora=agora, ocupados=ocupados, **k
    ).vagas


def _por_dia(horas) -> list[int]:
    return [n for _, n in sorted(Counter(h.date() for h in horas).items())]


def test_os_exemplos_do_modulo_valem():
    assert doctest.testmod(modulo).failed == 0


class TestORitmoSobeSoONecessario:
    @pytest.mark.parametrize(
        ("total", "ritmo"), [(1, 3), (15, 3), (16, 4), (20, 4), (21, 5), (25, 5), (90, 5)]
    )
    def test_um_degrau_de_cada_vez_ate_o_maximo(self, total, ritmo):
        assert ritmo_para(total, TIKTOK) == ritmo

    def test_o_maximo_abaixo_do_normal_nao_reduz_o_normal(self):
        assert ritmo_para(90, replace(TIKTOK, fila=RitmoDaFila(5, 2, 60))) == 3

    def test_o_youtube_longo_so_acelera_acima_de_quarenta(self):
        assert [ritmo_para(n, LONGOS) for n in (40, 41, 60, 200)] == [8, 9, 12, 12]

    def test_todo_destino_tem_meta_e_maximo_acima_do_normal(self):
        for parametros in PADRAO_POR_DESTINO.values():
            validar_ritmo_da_fila(parametros.fila)
            assert parametros.fila.maximo_por_dia > ritmo_normal(parametros)


class TestAMeta:
    def test_o_quinto_dia_cabe_e_o_sexto_nao(self):
        assert cabe_na_meta(datetime(2030, 1, 11, 22, 0, tzinfo=FUSO), TIKTOK, agora=SEGUNDA_10H)
        assert not cabe_na_meta(
            datetime(2030, 1, 12, 16, 0, tzinfo=FUSO), TIKTOK, agora=SEGUNDA_10H
        )

    def test_dia_sem_hora_pela_frente_nao_conta(self):
        tarde = datetime(2030, 1, 7, 23, 0, tzinfo=FUSO)
        assert cabe_na_meta(datetime(2030, 1, 12, 16, 0, tzinfo=FUSO), TIKTOK, agora=tarde)

    def test_so_os_dias_ativos_contam(self):
        fim_de_semana = replace(TIKTOK, dias_ativos=frozenset({5, 6}), fila=RitmoDaFila(2, 5, 60))
        assert cabe_na_meta(
            datetime(2030, 1, 13, 22, 0, tzinfo=FUSO), fim_de_semana, agora=SEGUNDA_10H
        )

    def test_desligado_cabe_sempre(self):
        longe = datetime(2030, 6, 1, 16, 0, tzinfo=FUSO)
        assert cabe_na_meta(longe, replace(TIKTOK, fila=None), agora=SEGUNDA_10H)


class TestAFilaQueCresce:
    def test_trinta_shorts_saem_em_seis_dias_e_nao_em_dez(self):
        antes = _horas(escalonar(30, TIKTOK, agora=SEGUNDA_10H, horizonte_dias=10))
        depois = _horas(_distribuir(30))

        assert _por_dia(antes) == [3] * 10
        assert _por_dia(depois) == [5] * 6

    def test_o_que_ficava_sem_data_ocupa_os_proximos_dias(self):
        marcados = _agendados(30)
        [sem_data] = escalonar(1, TIKTOK, agora=SEGUNDA_10H, ultimo=marcados[-1], horizonte_dias=10)
        assert sem_data.agendamento is None

        novos = _horas(_distribuir(6, ocupados=marcados))

        assert _por_dia(novos) == [2, 2, 2]
        assert novos[0].date() == SEGUNDA_10H.date()
        assert not set(novos) & set(marcados)

    def test_os_itens_saem_na_ordem_da_selecao(self):
        vagas = _distribuir(12)

        assert [v.posicao for v in vagas] == list(range(12))
        assert _horas(vagas) == sorted(_horas(vagas))

    def test_o_que_ja_saiu_hoje_conta_no_ritmo_do_dia(self):
        agora = datetime(2030, 1, 7, 18, 0, tzinfo=FUSO)
        manha = [datetime(2030, 1, 7, h, 0, tzinfo=FUSO) for h in (9, 11, 13)]

        novos = _horas(_distribuir(30, agora=agora, ocupados=manha))

        assert _por_dia(novos)[0] == 2


class TestAFilaQueEsvazia:
    def test_volta_ao_ritmo_normal_sem_guardar_estado(self):
        """A mesma fila de 30, vista dias depois, com o que ainda falta sair."""
        fila = _horas(_distribuir(30))
        ritmos = []
        for dias in range(6):
            agora = SEGUNDA_10H + timedelta(days=dias)
            restam = [h for h in fila if h > agora]
            ritmos.append(ritmo_para(len(restam), TIKTOK))

        assert ritmos == [5, 5, 4, 3, 3, 3]


class TestDiaSemVaga:
    def test_o_dia_no_ritmo_e_pulado(self):
        cheia = [datetime(2030, 1, 7, h, 0, tzinfo=FUSO) for h in (15, 16, 17, 19, 22)]

        novos = _horas(_distribuir(3, ocupados=cheia + _agendados(33)[3:]))

        assert SEGUNDA_10H.date() not in {h.date() for h in novos}

    def test_janela_forte_apertada_deixa_o_dia_abaixo_do_ritmo(self):
        """Sem hora forte livre, o extra não vai para a madrugada: vai para outro dia."""
        ritmo = replace(TIKTOK, fila=RitmoDaFila(5, 5, 250))

        assert max(_por_dia(_horas(_distribuir(30, ritmo)))) == 3


class TestAHoraExtra:
    def test_fica_na_janela_forte_na_grade_e_longe_da_propria_fila(self):
        horas = _horas(_distribuir(30))
        extras = [h for h in horas if f"{h:%H:%M}" not in TIKTOK.blocos]

        assert len(extras) == 12
        for extra in extras:
            assert (12 if extra.weekday() >= 5 else 15) <= extra.hour < 23
            assert extra.minute % 5 == 0
        folgas = [b - a for a, b in zip(horas, horas[1:], strict=False)]
        assert min(folgas) >= timedelta(minutes=60)

    def test_nao_cai_em_cima_da_outra_fila_do_tiktok(self):
        """Sem a vizinha, a extra das 17:30 bateria com a hora normal do horizontal."""
        horizontais = _agendados(30, HORIZONTAL)
        sozinho = {f"{h:%H:%M}" for h in _horas(_distribuir(30))}
        assert "17:30" in sozinho

        verticais = _horas(_distribuir(30, vizinha=FilaVizinha(horizontais, HORIZONTAL)))

        assert _por_dia(verticais) == [5] * 6
        distancias = [abs(v - h) for v in verticais for h in horizontais]
        assert min(distancias) >= DISTANCIA_ENTRE_FILAS

    def test_respeita_a_hora_normal_da_outra_ainda_que_vazia(self):
        verticais = _horas(_distribuir(30, vizinha=FilaVizinha((), HORIZONTAL)))

        assert not {f"{h:%H:%M}" for h in verticais} & set(HORIZONTAL.blocos)

    def test_os_longos_aceleram_em_mais_horarios_sem_apertar_o_intervalo(self):
        """Mais de 3 longos num período curto suspende as notificações do canal."""
        horas = _horas(_distribuir(60, LONGOS, horizonte_dias=365))
        normais = {"12:00", "12:15", "12:30", "12:45", "18:00", "18:15", "18:30", "18:45"}
        extras = [h for h in horas if f"{h:%H:%M}" not in normais]

        assert _por_dia(horas) == [12] * 5
        assert len(extras) == 20
        assert min(abs(e - h) for e in extras for h in horas if h != e) >= timedelta(minutes=60)

    def test_sem_referencia_do_publico_usa_a_tarde_e_a_noite(self):
        vagas = distribuir_fila_grande(20, TIKTOK, (), agora=SEGUNDA_10H, ocupados=()).vagas

        assert all(16 <= h.hour < 23 for h in _horas(vagas))


class TestOHorizonteDeDezDias:
    def test_nem_no_maximo_cabe_e_o_resto_fica_sem_data(self):
        vagas = _distribuir(53)

        assert _por_dia(_horas(vagas)) == [5] * 10
        assert [v.motivo for v in vagas[50:]] == [
            "não cabe nos 10 dias que a plataforma deixa agendar"
        ] * 3

    def test_nada_passa_da_hora_do_limite(self):
        limite = SEGUNDA_10H + timedelta(days=10)
        assert max(_horas(_distribuir(80))) <= limite


@pytest.mark.parametrize(
    ("ritmo", "trecho"),
    [
        (RitmoDaFila(0, 5, 60), "meta da fila"),
        (RitmoDaFila(5, 0, 60), "máximo por dia"),
        (RitmoDaFila(5, 5, 0), "intervalo dos extras"),
    ],
)
def test_recusa_com_a_frase_certa(ritmo, trecho):
    with pytest.raises(EscalonamentoInvalido, match=trecho):
        validar_ritmo_da_fila(ritmo)


def test_parametros_montados_sem_fila_ficam_com_o_ritmo_fixo():
    assert ParametrosDoDestino(("16:00",), 1, 1, 60).fila is None
