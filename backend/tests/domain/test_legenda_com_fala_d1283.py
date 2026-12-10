"""D-1283: legenda só de ruído não passa por legenda boa (RN-47).

A live pVpYFXQS5Gk chegou com 215 trechos e 2.640 caracteres em 76 minutos — 35
por minuto, quase tudo "Língua estrangeira", "Fore!" e "[música]". As lives
saudáveis da PROD vão de 435 a 2.750 caracteres por minuto (medido em 09/12/2026).
"""

import pytest
from app.domain.projeto.legenda_com_fala import (
    DENSIDADE_MINIMA,
    caracteres_por_minuto,
    exigir_fala,
    tem_fala,
)
from app.domain.projeto.transcricao_utils import TranscricaoIndisponivelError

_RUIDO = ["Língua estrangeira.", "Fore!", "estrangeiro.", "[música]"]


def _live_so_ruido(minutos: int = 76, trechos: int = 215) -> list[dict]:
    """A forma da live degenerada: palavras soltas espalhadas pela live inteira."""
    passo = minutos * 60 / trechos
    return [
        {"start": i * passo, "end": i * passo + 2, "texto": _RUIDO[i % len(_RUIDO)]}
        for i in range(trechos)
    ]


def _live_falada(minutos: int = 10) -> list[dict]:
    """Fala contínua: uma frase de ~45 caracteres a cada 4 s (~675 por minuto)."""
    frase = "então a gente precisa discutir isso com calma"
    return [{"start": s, "end": s + 4, "texto": frase} for s in range(0, minutos * 60, 4)]


class TestTemFala:
    def test_a_live_so_de_ruido_nao_tem_fala(self):
        assert caracteres_por_minuto(_live_so_ruido()) < 40
        assert not tem_fala(_live_so_ruido())

    def test_a_live_falada_tem_fala(self):
        assert caracteres_por_minuto(_live_falada()) > DENSIDADE_MINIMA
        assert tem_fala(_live_falada())

    def test_o_piso_fica_entre_as_degeneradas_e_a_saudavel_mais_rala(self):
        # Calibração da PROD (09/12/2026): a saudável mais rala tem 435 por minuto; as
        # degeneradas, 35 e 67. Um piso fora desse vão recusa live boa ou aceita ruído.
        def com_densidade(por_minuto: int) -> list[dict]:
            return [
                {"start": m * 60, "end": m * 60 + 60, "texto": "x" * por_minuto} for m in range(10)
            ]

        assert tem_fala(com_densidade(435))
        assert tem_fala(com_densidade(DENSIDADE_MINIMA))
        assert not tem_fala(com_densidade(DENSIDADE_MINIMA - 1))
        assert not tem_fala(com_densidade(67))
        assert 67 < DENSIDADE_MINIMA < 435

    def test_legenda_vazia_nao_tem_fala(self):
        assert not tem_fala([])

    def test_aceita_o_tempo_em_hh_mm_ss(self):
        falas = [
            {"inicio": f"00:00:{s:02d}.000", "fim": f"00:00:{s + 4:02d}.000", "texto": "x" * 60}
            for s in range(0, 56, 4)
        ]
        assert tem_fala(falas)


class TestExigirFala:
    def test_reprova_a_live_so_de_ruido_dizendo_o_porque(self):
        with pytest.raises(TranscricaoIndisponivelError, match="sem fala") as erro:
            exigir_fala(_live_so_ruido())
        assert "Refazer transcrição" in str(erro.value)

    def test_reprova_a_legenda_vazia(self):
        with pytest.raises(TranscricaoIndisponivelError, match="sem fala"):
            exigir_fala([])

    def test_devolve_a_live_falada_limpa_e_ordenada(self):
        falas = list(reversed(_live_falada(minutos=2)))
        limpa = exigir_fala(falas)
        assert [f["start"] for f in limpa] == sorted(f["start"] for f in falas)
