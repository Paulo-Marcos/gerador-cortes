"""D-497: o RECORTE da transcricao que as IAs do short leem.

E ele que decide em que relogio o modelo pensa. Um erro aqui nao levanta excecao
nenhuma: o texto sai prometendo uma fala que o trecho nao tem.
"""

from app.domain.short.cenas_short_ia import recortar_transcricao

FALA = [
    {"start": 0.0, "fim": 5.0, "texto": "abertura do bruto"},
    {"start": 20.0, "fim": 24.0, "texto": "antes do trecho"},
    {"start": 30.0, "fim": 34.0, "texto": "primeira do trecho"},
    {"start": 40.0, "fim": 44.0, "texto": "segunda do trecho"},
    {"start": 90.0, "fim": 94.0, "texto": "depois do trecho"},
]


class TestRecorte:
    def test_so_entra_o_que_toca_a_janela(self):
        janela = recortar_transcricao(FALA, 30.0, 60.0)

        assert [s["texto"] for s in janela] == ["primeira do trecho", "segunda do trecho"]

    def test_o_relogio_volta_zerado_no_short(self):
        """A cena vive na timeline do SHORT.

        Se o prompt levasse os tempos do bruto, toda cena voltaria deslocada
        pelo inicio do trecho — e o sintoma seria uma cena no instante errado,
        sem nada no codigo apontando para a conversao que faltou.
        """
        janela = recortar_transcricao(FALA, 30.0, 60.0)

        assert [s["start"] for s in janela] == [0.0, 10.0]

    def test_a_fala_que_atravessa_o_corte_entra_com_tempo_negativo(self):
        """Ela e a que ABRE o short, pela metade.

        Deixa-la de fora daria ao modelo um comeco que o espectador nao vai
        ouvir; zerar o tempo dela mentiria sobre onde ela esta.
        """
        janela = recortar_transcricao(FALA, 22.0, 35.0)

        assert janela[0]["start"] == -2.0

    def test_sem_fim_no_segmento_vale_ate_o_proximo(self):
        """E como o resto do projeto le uma transcricao por segmentos."""
        sem_fim = [{"start": 0.0, "texto": "longa"}, {"start": 50.0, "texto": "outra"}]

        janela = recortar_transcricao(sem_fim, 10.0, 20.0)

        assert [s["texto"] for s in janela] == ["longa"]

    def test_janela_invertida_nao_recorta_nada(self):
        assert recortar_transcricao(FALA, 30.0, 30.0) == []

    def test_o_segmento_original_nao_e_mutado(self):
        """A transcricao do corte e compartilhada; rebasear no lugar a corromperia."""
        original = [dict(s) for s in FALA]

        recortar_transcricao(FALA, 30.0, 60.0)

        assert FALA == original
