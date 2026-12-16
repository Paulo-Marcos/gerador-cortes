"""D-1293: a fala cortada numa ponta mantém o que ficou.

`recalcular_transcricao` levava o começo e o fim da fala ao tempo do corte um de
cada vez. Quando uma das pontas caía num trecho removido (ou fora do corte), ela
copiava a outra, a duração dava zero e a fala INTEIRA era jogada fora, junto com
as palavras que continuavam no vídeo. Aqui a fala é cortada pelos pedaços que
ficam: começo e fim do segmento na emenda, texto das palavras que sobraram.

A fala de referência vai de 100 a 104 s, com uma palavra a cada 0,8 s.
"""

import random

import pytest
from app.services.timeline_math import TimelineMath

_TEXTOS = ["um", "dois", "tres", "quatro", "cinco"]


def _fala_do_youtube() -> dict:
    """Só o começo de cada palavra, como a legenda do YouTube entrega."""
    palavras = [{"texto": t, "inicio_seg": 100.0 + 0.8 * i} for i, t in enumerate(_TEXTOS)]
    return {"start": 100.0, "end": 104.0, "texto": " ".join(_TEXTOS), "palavras": palavras}


def _fala_do_computador() -> dict:
    """Começo e fim de cada palavra, como o faster-whisper entrega (RN-49)."""
    palavras = [
        {"texto": t, "inicio_seg": 100.0 + 0.8 * i, "fim_seg": 100.0 + 0.8 * i + 0.7}
        for i, t in enumerate(_TEXTOS)
    ]
    return {"start": 100.0, "end": 104.0, "texto": " ".join(_TEXTOS), "palavras": palavras}


def _sem_palavras() -> dict:
    return {"start": 100.0, "end": 104.0, "texto": "um dois tres quatro cinco"}


def _corte(fala: dict, *mantidos: tuple[float, float]) -> list[dict]:
    return TimelineMath.recalcular_transcricao(
        [fala], [{"start": ini, "end": fim} for ini, fim in mantidos]
    )


def _textos(final: list[dict]) -> list[str]:
    return [p["texto"] for item in final for p in item.get("palavras", [])]


@pytest.mark.parametrize("fala", [_fala_do_youtube, _fala_do_computador], ids=["youtube", "local"])
class TestFalaComPalavras:
    def test_removido_a_partir_do_fim_da_fala(self, fala):
        # Fica 100 → 103,2: as quatro primeiras palavras. A quinta começa na emenda.
        final = _corte(fala(), (90.0, 103.2), (110.0, 120.0))

        assert len(final) == 1
        item = final[0]
        assert (item["start"], item["end"]) == (10.0, 13.2)
        assert (item["inicio"], item["fim"]) == (10.0, 13.2)
        assert _textos(final) == ["um", "dois", "tres", "quatro"]
        assert item["texto"] == "um dois tres quatro"

    def test_removido_ate_o_comeco_da_fala(self, fala):
        # Some 90 → 100,8: a primeira palavra fica no trecho removido.
        final = _corte(fala(), (100.8, 120.0))

        assert len(final) == 1
        item = final[0]
        assert (item["start"], item["end"]) == (0.0, 3.2)
        assert _textos(final) == ["dois", "tres", "quatro", "cinco"]
        assert item["texto"] == "dois tres quatro cinco"
        assert item["palavras"][0]["inicio_seg"] == 0.0

    def test_removido_no_meio_da_fala(self, fala):
        # Some 101,6 → 102,4 (a terceira palavra); a emenda une 101,6 com 102,4.
        final = _corte(fala(), (90.0, 101.6), (102.4, 120.0))

        assert len(final) == 1
        item = final[0]
        assert (item["start"], item["end"]) == (10.0, 13.2)
        assert _textos(final) == ["um", "dois", "quatro", "cinco"]
        assert item["texto"] == "um dois quatro cinco"
        assert [p["inicio_seg"] for p in item["palavras"]] == [10.0, 10.8, 11.6, 12.4]

    def test_fala_com_tudo_removido_some(self, fala):
        assert _corte(fala(), (90.0, 99.0), (105.0, 120.0)) == []

    def test_o_corte_acaba_no_meio_da_fala(self, fala):
        # A última fala do corte atravessa o fim dele: a parte de dentro fica.
        final = _corte(fala(), (90.0, 102.0))

        assert [item["texto"] for item in final] == ["um dois tres"]
        assert (final[0]["start"], final[0]["end"]) == (10.0, 12.0)

    def test_o_corte_comeca_no_meio_da_fala(self, fala):
        final = _corte(fala(), (101.0, 120.0))

        # "dois" começa antes do corte (100,8): o som dele não está no vídeo.
        assert [item["texto"] for item in final] == ["tres quatro cinco"]
        assert (final[0]["start"], final[0]["end"]) == (0.0, 3.0)


class TestPalavraNaEmendaDaLegendaDoYoutube:
    def test_a_primeira_palavra_do_trecho_removido_nao_sobra(self):
        # A palavra "tres" começa em 101,6, justo onde o trecho removido começa
        # (o desvio é encaixado no começo de uma palavra, `snap_desvios`).
        final = _corte(_fala_do_youtube(), (90.0, 101.6), (103.2, 120.0))

        assert _textos(final) == ["um", "dois", "cinco"]
        assert final[0]["texto"] == "um dois cinco"

    def test_palavra_que_comeca_na_borda_final_do_corte_nao_sobra(self):
        final = _corte(_fala_do_youtube(), (90.0, 102.4))

        assert _textos(final) == ["um", "dois", "tres"]


class TestFalaSemPalavras:
    """Dado legado: o texto não se divide, então só fica quem ficou na maior parte."""

    def test_corte_no_fim_com_a_maior_parte_dentro_mantem_o_texto(self):
        final = _corte(_sem_palavras(), (90.0, 103.2))

        assert [item["texto"] for item in final] == ["um dois tres quatro cinco"]
        assert (final[0]["start"], final[0]["end"]) == (10.0, 13.2)
        assert "palavras" not in final[0]

    def test_corte_no_comeco_com_a_maior_parte_dentro_mantem_o_texto(self):
        final = _corte(_sem_palavras(), (100.8, 120.0))

        assert [item["texto"] for item in final] == ["um dois tres quatro cinco"]
        assert (final[0]["start"], final[0]["end"]) == (0.0, 3.2)

    def test_so_um_pedaco_pequeno_dentro_nao_leva_o_texto_de_quem_ficou_fora(self):
        # Fica 0,4 s de 4: levar a frase inteira mostraria o que o corte não tem.
        assert _corte(_sem_palavras(), (90.0, 100.4)) == []
        assert _corte(_sem_palavras(), (103.6, 120.0)) == []

    def test_removido_no_meio_continua_como_sempre(self):
        # Mesmo quando quase tudo saiu: as duas pontas da fala estão no corte, e era
        # assim que a transcrição de cortes já validados saía.
        final = _corte(_sem_palavras(), (90.0, 100.5), (103.5, 120.0))

        assert [item["texto"] for item in final] == ["um dois tres quatro cinco"]
        assert (final[0]["start"], final[0]["end"]) == (10.0, 11.0)

    def test_removido_no_meio_com_a_maior_parte_dentro(self):
        final = _corte(_sem_palavras(), (90.0, 101.0), (102.0, 120.0))

        assert [item["texto"] for item in final] == ["um dois tres quatro cinco"]
        assert (final[0]["start"], final[0]["end"]) == (10.0, 13.0)


def test_o_rotulo_de_falante_acompanha_a_parte_que_ficou():
    fala = {**_fala_do_computador(), "speaker": "SPEAKER_01"}

    final = _corte(fala, (90.0, 102.0))

    assert final[0]["speaker"] == "SPEAKER_01"


# ─── o que não encosta em trecho removido sai igual ao de antes ──────────────


def _palavras_antes_da_d1293(palavras, segmentos: list[dict]) -> list[dict]:
    """O mapa de palavras de main: sem `fim_seg`, a borda final do trecho valia."""
    saida = []
    for palavra in palavras or []:
        inicio = palavra["inicio_seg"]
        fim = palavra.get("fim_seg")
        if fim is not None and fim > inicio:
            janela = TimelineMath._janela_no_corte(inicio, fim, segmentos)
            if janela is not None:
                saida.append({**palavra, "inicio_seg": janela[0], "fim_seg": janela[1]})
            continue
        novo = TimelineMath.mapear_tempo_linear(inicio, segmentos)
        if novo is not None:
            sem_fim = {k: v for k, v in palavra.items() if k != "fim_seg"}
            saida.append({**sem_fim, "inicio_seg": round(novo, 3)})
    return saida


def _recalcular_antes_da_d1293(transcricao: list[dict], segmentos: list[dict]) -> list[dict]:
    """O comportamento anterior (D-1291), só para a prova de equivalência."""
    min_start = min((float(s["start"]) for s in segmentos), default=0.0)
    saida = []
    for item in transcricao:
        t_start = float(item["start"])
        t_end = float(item["end"])
        if t_start < min_start - 0.005:
            continue
        ini = TimelineMath.mapear_tempo_linear(t_start, segmentos)
        fim = TimelineMath.mapear_tempo_linear(t_end, segmentos)
        if ini is None and fim is None:
            continue
        ini = fim if ini is None else ini
        fim = ini if fim is None else fim
        if ini >= fim:
            continue
        novo = item.copy()
        novo["start"], novo["end"] = round(ini, 3), round(fim, 3)
        novo["inicio"], novo["fim"] = novo["start"], novo["end"]
        palavras = _palavras_antes_da_d1293(item.get("palavras"), segmentos)
        if palavras:
            novo["palavras"] = palavras
        else:
            novo.pop("palavras", None)
        saida.append(novo)
    saida.sort(key=lambda i: float(i["start"]))
    return saida


def _sorteio(rng: random.Random) -> tuple[list[dict], list[dict]]:
    """Corte com trechos removidos e falas inteiras DENTRO de um trecho mantido."""
    mantidos, cursor = [], rng.uniform(0, 500)
    for _ in range(rng.randint(1, 4)):
        tamanho = rng.uniform(20, 120)
        mantidos.append({"start": cursor, "end": cursor + tamanho})
        cursor += tamanho + rng.uniform(1, 40)
    falas = []
    for seg in mantidos:
        t = seg["start"] + rng.uniform(0, 3)
        while t < seg["end"] - 6:
            falas.append(_fala_sorteada(rng, t))
            t += rng.uniform(4, 9)
    return falas, mantidos


def _fala_sorteada(rng: random.Random, inicio: float) -> dict:
    n = rng.randint(0, 6)
    dur = rng.uniform(0.5, 3.5)
    fala = {"start": inicio, "end": inicio + dur, "texto": " ".join(f"p{i}" for i in range(n))}
    if n:
        passo = dur / n
        com_fim = rng.random() < 0.5
        palavras = []
        for i in range(n):
            palavra = {"texto": f"p{i}", "inicio_seg": inicio + i * passo}
            if com_fim:
                palavra["fim_seg"] = inicio + i * passo + passo * 0.9
            palavras.append(palavra)
        fala["palavras"] = palavras
    return fala


def test_fala_que_nao_encosta_em_trecho_removido_sai_identica_em_2000_casos():
    rng = random.Random(1293)
    total = 0
    for _ in range(2000):
        falas, mantidos = _sorteio(rng)
        # O mapa antigo conta a fala por inteiro: fala só dentro de um trecho mantido.
        assert TimelineMath.recalcular_transcricao(falas, mantidos) == (
            _recalcular_antes_da_d1293(falas, mantidos)
        )
        total += len(falas)
    assert total > 5000


# ─── o que os leitores da transcrição recebem agora ──────────────────────────


def _corte_sorteado(rng: random.Random) -> tuple[list[dict], list[dict]]:
    """Falas atravessando trechos removidos e o limite do corte."""
    mantidos, cursor = [], 100.0
    for _ in range(rng.randint(1, 3)):
        tamanho = rng.uniform(5, 40)
        mantidos.append({"start": cursor, "end": cursor + tamanho})
        cursor += tamanho + rng.uniform(0.5, 15)
    falas, t = [], 90.0
    while t < cursor + 10:
        falas.append(_fala_sorteada(rng, t))
        t += rng.uniform(1, 5)
    return falas, mantidos


def test_toda_fala_devolvida_e_inteira_para_quem_le():
    """Início < fim, palavras dentro da fala, texto = palavras e a granularização lê."""
    from app.domain.corte.snap_desvios import achatar_palavras
    from app.domain.projeto.transcricao_utils import dividir_segmentos_longos

    rng = random.Random(7)
    for _ in range(500):
        falas, mantidos = _corte_sorteado(rng)
        final = TimelineMath.recalcular_transcricao(falas, mantidos)
        duracao = sum(s["end"] - s["start"] for s in mantidos)
        for item in final:
            assert 0 <= item["start"] < item["end"] <= duracao + 0.001
            assert (item["inicio"], item["fim"]) == (item["start"], item["end"])
            palavras = item.get("palavras", [])
            for p in palavras:
                assert item["start"] - 0.002 <= p["inicio_seg"] < item["end"] + 0.002
        # Os leitores de palavra (legenda do short, cenas, momento da frase) recebem
        # a lista achatada e crescente.
        tempos = [p["inicio_seg"] for p in achatar_palavras(final)]
        assert tempos == sorted(tempos)
        dividir_segmentos_longos(final, max_duracao=4.0, max_palavras=6)


def test_o_texto_do_segmento_bate_com_as_palavras_quando_alguma_saiu():
    rng = random.Random(11)
    reconstruidos = 0
    for _ in range(500):
        falas, mantidos = _corte_sorteado(rng)
        for fala in falas:
            for item in TimelineMath.recalcular_transcricao([fala], mantidos):
                palavras = item.get("palavras", [])
                if palavras and len(palavras) < len(fala["palavras"]):
                    assert item["texto"] == " ".join(p["texto"] for p in palavras)
                    reconstruidos += 1
                elif palavras:
                    assert item["texto"] == fala["texto"]
    assert reconstruidos > 100


def test_blocos_fora_de_ordem_levam_a_fala_para_onde_ela_toca():
    # D-576: o bloco [102, 120] toca primeiro, o [90, 101] depois. A fala de 100 a
    # 104 s só tem o pedaço 100 → 101 no segundo bloco (28 → 29 no vídeo): as
    # palavras de depois do 101 tocam em outro lugar e não entram nela.
    final = _corte(_fala_do_youtube(), (102.0, 120.0), (90.0, 101.0))

    assert len(final) == 1
    segundo = final[0]
    assert (segundo["start"], segundo["end"]) == (28.0, 29.0)
    assert segundo["texto"] == "um dois"
    assert [p["inicio_seg"] for p in segundo["palavras"]] == [28.0, 28.8]
