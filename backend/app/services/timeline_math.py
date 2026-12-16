from app.core.logging import operational_debug
from app.domain.compartilhado.time_convert import hms_to_seg

# Só as primeiras palavras vão ao log, para não inundar o console.
_PALAVRAS_NO_LOG = 5

# Folga para o arredondamento de float na borda de um trecho.
_TOLERANCIA_SEG = 0.005


def _tempo_da_fala(valor: object) -> float:
    try:
        return float(valor)  # type: ignore[arg-type]
    except ValueError:
        return hms_to_seg(str(valor))


def _numero(valor: object) -> float | None:
    try:
        return float(valor)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


class TimelineMath:
    @staticmethod
    def mapear_tempo_linear(
        tempo_original: float, segmentos_mantidos: list[dict[str, float]]
    ) -> float | None:
        """
        Mapeia um timestamp do vídeo original para a nova timeline contínua (Editada).
        Usa uma pequena tolerância (epsilon) para lidar com arredondamentos de float.

        `segmentos_mantidos` vem na ORDEM EM QUE TOCAM, que desde o D-576 pode não
        ser a cronológica (arranjo de blocos). Por isso a varredura percorre a lista
        inteira: o atalho antigo — `return None` assim que o tempo ficava atrás do
        segmento da vez — só valia para entrada ordenada, e com a ordem embaralhada
        descartaria em silêncio toda palavra de um bloco movido para trás. Para
        entrada cronológica o resultado é idêntico (tempo em buraco de desvio não
        casa com nenhum segmento e cai no `None` do fim).
        """
        tempo_acumulado = 0.0
        epsilon = _TOLERANCIA_SEG

        for seg in segmentos_mantidos:
            start = float(seg["start"])
            end = float(seg["end"])

            # Se o tempo original está dentro do segmento (com tolerância)
            if (start - epsilon) <= tempo_original <= (end + epsilon):
                # Clipa o offset para garantir que não seja negativo
                offset_dentro_do_seg = max(0.0, tempo_original - start)
                return round(tempo_acumulado + offset_dentro_do_seg, 4)

            tempo_acumulado += end - start

        return None

    @staticmethod
    def recalcular_transcricao(
        transcricao_original: list[dict], segmentos_mantidos: list[dict[str, float]]
    ) -> list[dict]:
        """Remapeia timestamps da transcrição para a timeline editada (sem desvios).

        D-576: `segmentos_mantidos` chega na ORDEM DE EXIBIÇÃO e é consumido assim —
        ordená-lo aqui destruiria justamente a informação que o arranjo de blocos
        carrega. A transcrição de saída é reordenada no fim pelos tempos NOVOS,
        porque a leitura da live deixa de valer como ordem quando os blocos trocam
        de lugar.

        D-1293: a fala que um trecho removido (ou o limite do corte) corta numa das
        pontas mantém a parte que ficou. Antes, cada ponta era mapeada sozinha; a que
        caía fora copiava a outra, a duração dava zero e a fala inteira — com as
        palavras que continuavam no vídeo — era descartada.
        """
        nova_transcricao: list[dict] = []
        for item in transcricao_original:
            fala = TimelineMath._fala_no_corte(item, segmentos_mantidos)
            if fala is None:
                continue
            # Log apenas para as primeiras 5 falas para não inundar o console
            if len(nova_transcricao) < _PALAVRAS_NO_LOG:
                operational_debug(
                    "TimelineMath", f"Remap: '{item.get('texto')}' -> {fala['start']}"
                )
            nova_transcricao.append(fala)

        nova_transcricao.sort(key=lambda item: float(item["start"]))
        return nova_transcricao

    @staticmethod
    def _fala_no_corte(item: dict, segmentos_mantidos: list[dict[str, float]]) -> dict | None:
        """A fala no tempo do corte, só com a parte que ficou; `None` se nada ficou."""
        try:
            # O backend usa "inicio" e "fim" ou "start" e "end"
            t_start = _tempo_da_fala(item.get("start", item.get("inicio", 0)))
            t_end = _tempo_da_fala(item.get("end", item.get("fim", 0)))
        except (AttributeError, TypeError, ValueError):
            return None

        janela = TimelineMath._janela_da_fala(t_start, t_end, segmentos_mantidos)
        if janela is None:
            return None
        inicio, fim, mantido, pontas_no_corte = janela

        novo_item = item.copy()
        novo_item["start"] = novo_item["inicio"] = round(inicio, 3)
        novo_item["end"] = novo_item["fim"] = round(fim, 3)

        # As `palavras` (D-337) vem em tempo ABSOLUTO, igual ao `start` do
        # segmento, e o `item.copy()` acima as trazia INTACTAS para uma
        # transcricao ja rebaseada. A granularizacao corta pelas bordas
        # reais (`_dividir_por_bordas_reais`), entao todo segmento longo o
        # bastante para ser dividido saia em tempo de LIVE no meio de uma
        # transcricao relativa — e as cenas geradas dali nasciam com a
        # posicao na live. Segmento curto passava intacto, o que produzia a
        # mistura observada (cena 11 em 8804s num corte de 613s).
        original = item.get("palavras")
        remapeadas = TimelineMath._remapear_palavras(original, segmentos_mantidos)
        ficaram = [
            p
            for p in remapeadas
            if inicio - _TOLERANCIA_SEG <= p["inicio_seg"] <= fim + _TOLERANCIA_SEG
        ]
        com_tempo = [
            p
            for p in (original if isinstance(original, list) else [])
            if isinstance(p, dict) and _numero(p.get("inicio_seg")) is not None
        ]
        tinha_palavras = bool(com_tempo)
        if ficaram:
            novo_item["palavras"] = ficaram
            if len(ficaram) < len(com_tempo):
                novo_item["texto"] = " ".join(str(p.get("texto", "")).strip() for p in ficaram)
            return novo_item
        novo_item.pop("palavras", None)
        # Com palavras e nenhuma ficou, a fala toda está fora. Sem palavras (dado
        # legado) o texto não se divide: leva-se a frase quando as duas pontas dela
        # estão no corte (era assim antes, e o operador já validou cortes assim) ou
        # quando a maior parte ficou; senão o corte mostraria o que foi dito fora dele.
        if tinha_palavras or not (pontas_no_corte or mantido * 2 >= t_end - t_start):
            return None
        return novo_item

    @staticmethod
    def _janela_da_fala(
        t_start: float, t_end: float, segmentos_mantidos: list[dict[str, float]]
    ) -> tuple[float, float, float, bool] | None:
        """Começo e fim da fala no corte, quantos segundos dela ficaram e se as duas
        pontas dela estão no corte.

        A fala é cortada pelos trechos mantidos. Vale a primeira sequência de
        pedaços que tocam colados no vídeo (a emenda de um trecho removido é uma
        sequência só); pedaços que o arranjo de blocos (D-576) levou para outro
        lugar ficam de fora, porque uma fala não toca em dois lugares.
        """
        # (onde começa na live, posição na lista, início no corte, fim no corte, onde acaba na live)
        pedacos = []
        acumulado = 0.0
        for posicao, seg in enumerate(segmentos_mantidos):
            comeca, acaba = float(seg["start"]), float(seg["end"])
            de, ate = max(t_start, comeca), min(t_end, acaba)
            if ate > de:
                pedacos.append(
                    (de, posicao, acumulado + (de - comeca), acumulado + (ate - comeca), ate)
                )
            acumulado += acaba - comeca
        if not pedacos:
            return None
        pedacos.sort()
        sequencia = [pedacos[0]]
        for pedaco in pedacos[1:]:
            if pedaco[1] != sequencia[-1][1] + 1:
                break
            sequencia.append(pedaco)
        # Mesmo arredondamento do `mapear_tempo_linear`: o que não encosta em
        # trecho removido sai igual ao de antes.
        inicio = round(sequencia[0][2], 4)
        fim = round(sequencia[-1][3], 4)
        if round(fim, 3) <= round(inicio, 3):
            return None
        # Quanto da fala ficou (soma do tamanho dos pedaços da sequência).
        mantido = sum(p[3] - p[2] for p in sequencia)
        pontas = (
            sequencia[0][0] <= t_start + _TOLERANCIA_SEG
            and sequencia[-1][4] >= t_end - _TOLERANCIA_SEG
        )
        return inicio, fim, mantido, pontas

    @staticmethod
    def _remapear_palavras(
        palavras: object, segmentos_mantidos: list[dict[str, float]]
    ) -> list[dict]:
        """Reposiciona o timing por palavra na timeline editada.

        Mesmo mapeamento do segmento que as contem. Palavra que cai dentro de um
        trecho removido some — ela nao existe no video final.
        """
        if not isinstance(palavras, list):
            return []
        remapeadas = (
            TimelineMath._remapear_palavra(palavra, segmentos_mantidos)
            for palavra in palavras
            if isinstance(palavra, dict)
        )
        return [palavra for palavra in remapeadas if palavra is not None]

    @staticmethod
    def _remapear_palavra(palavra: dict, segmentos_mantidos: list[dict[str, float]]) -> dict | None:
        """A palavra no tempo do corte, ou `None` quando ela não toca nele.

        Só a live transcrita no computador (RN-49) traz `fim_seg`; a legenda do
        YouTube diz apenas o começo. O fim que não vem depois do começo é descartado:
        deixado no tempo da live, ele pareceria válido no corte (D-1291).
        """
        inicio = _numero(palavra.get("inicio_seg"))
        if inicio is None:
            return None
        fim = _numero(palavra.get("fim_seg"))
        if fim is not None and fim > inicio:
            janela = TimelineMath._janela_no_corte(inicio, fim, segmentos_mantidos)
            if janela is None:
                return None
            return {**palavra, "inicio_seg": janela[0], "fim_seg": janela[1]}

        # A palavra que começa na borda final de um trecho mantido não tem som ali:
        # o trecho removido é encaixado no começo de uma palavra (`snap_desvios`),
        # e `mapear_tempo_linear` inclui a borda final, então a primeira palavra do
        # que saiu sobrava na emenda.
        janela = TimelineMath._janela_no_corte(inicio, inicio, segmentos_mantidos)
        if janela is None:
            return None
        sem_fim = {chave: valor for chave, valor in palavra.items() if chave != "fim_seg"}
        # Mesmo arredondamento de sempre (4 casas, depois 3): a fala que não encosta
        # em trecho removido sai igual.
        novo = TimelineMath.mapear_tempo_linear(inicio, segmentos_mantidos)
        return {**sem_fim, "inicio_seg": round(novo or 0.0, 3)}

    @staticmethod
    def _janela_no_corte(
        inicio: float, fim: float, segmentos_mantidos: list[dict[str, float]]
    ) -> tuple[float, float] | None:
        """Começo e fim no corte do pedaço da palavra que toca onde ela começa.

        O fim para na borda do trecho mantido: o que vem depois foi removido ou, com
        os blocos fora de ordem (D-576), toca em outro lugar. A palavra que começa na
        borda final não tem som ali. É o caso comum, porque o trecho removido é
        encaixado no começo de uma palavra (`snap_desvios`).
        """
        acumulado = 0.0
        for seg in segmentos_mantidos:
            comeca, acaba = float(seg["start"]), float(seg["end"])
            if comeca - _TOLERANCIA_SEG <= inicio < acaba - _TOLERANCIA_SEG:
                return (
                    round(acumulado + max(0.0, inicio - comeca), 3),
                    round(acumulado + min(fim, acaba) - comeca, 3),
                )
            acumulado += acaba - comeca
        return None

    @staticmethod
    def gerar_ffconcat_file(
        segmentos_mantidos: list[dict[str, float]], filepath_video_original: str
    ) -> str:
        """Gera conteúdo para ffmpeg -f concat com inpoint/outpoint."""
        linhas = []
        for seg in sorted(segmentos_mantidos, key=lambda x: float(x["start"])):
            caminho_limpo = filepath_video_original.replace("'", "\\'")
            linhas.append(f"file '{caminho_limpo}'")
            linhas.append(f"inpoint {float(seg['start']):.3f}")
            linhas.append(f"outpoint {float(seg['end']):.3f}")

        return "\n".join(linhas)
