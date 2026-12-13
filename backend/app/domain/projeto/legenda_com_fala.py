"""Legenda só serve se tiver fala (RN-47, D-1283).

A legenda automática do YouTube às vezes chega degenerada: palavras soltas e
marcas de ruído ("Língua estrangeira", "Fore!", "[música]") no lugar da fala.
Gravada como se fosse boa, ela alimentava a IA com nada: "Gerar trechos" devolvia
zero, em Claude e Gemini, sem dizer por quê.

A régua é a densidade: caracteres por minuto entre a primeira e a última fala.
Medido nas lives da PROD em 09/12/2026: as saudáveis vão de 435 a 2.750; as duas
degeneradas, 35 (pVpYFXQS5Gk) e 67 (jMHM-HpxQ2o). O piso fica entre os dois grupos.
"""

from app.domain.compartilhado.time_convert import to_seg
from app.domain.projeto.transcricao_utils import (
    TranscricaoIndisponivelError,
    limpar_e_ordenar_transcricao,
)

DENSIDADE_MINIMA = 200  # caracteres por minuto

# Sem isto, uma legenda de uma fala só (início = fim) dividiria por zero.
_DURACAO_MINIMA_SEG = 1.0


def caracteres_por_minuto(transcricao: list[dict]) -> float:
    falas = [f for f in transcricao if str(f.get("texto", f.get("text", ""))).strip()]
    if not falas:
        return 0.0
    inicios = [to_seg(f.get("start", f.get("inicio"))) for f in falas]
    fins = [to_seg(f.get("end", f.get("fim"))) for f in falas]
    duracao = max(max(fins), max(inicios)) - min(inicios)
    caracteres = sum(len(str(f.get("texto", f.get("text", ""))).strip()) for f in falas)
    return caracteres / (max(duracao, _DURACAO_MINIMA_SEG) / 60)


def tem_fala(transcricao: list[dict]) -> bool:
    return caracteres_por_minuto(transcricao) >= DENSIDADE_MINIMA


def exigir_fala(transcricao: list[dict]) -> list[dict]:
    """A transcrição limpa e ordenada, ou o motivo de ela não servir.

    O erro é o mesmo da legenda que o YouTube ainda não publicou (D-444): quem já
    sabe tratar um — o projeto em `erro` com o motivo na tela, o "Refazer
    transcrição" que responde 400 — trata o outro sem mudar.
    """
    limpa = limpar_e_ordenar_transcricao(transcricao)
    densidade = caracteres_por_minuto(limpa)
    if densidade < DENSIDADE_MINIMA:
        raise TranscricaoIndisponivelError(
            f"A legenda automática do YouTube veio sem fala: {densidade:.0f} caracteres "
            f"por minuto, e uma live falada passa de 400. Costuma ser a legenda ainda em "
            "processamento no YouTube. O vídeo já está baixado: use 'Refazer transcrição' "
            "mais tarde."
        )
    return limpa


def exigir_fala_do_audio(transcricao: list[dict]) -> list[dict]:
    """A mesma régua para a transcrição feita no computador (RN-49, D-1286).

    Um áudio que o faster-whisper devolve quase mudo (live sem som, trilha só de
    música) não vira transcrição gravada: a IA leria nada, como lia o ruído.
    """
    limpa = limpar_e_ordenar_transcricao(transcricao)
    densidade = caracteres_por_minuto(limpa)
    if densidade < DENSIDADE_MINIMA:
        raise TranscricaoIndisponivelError(
            f"O áudio transcrito no computador também veio sem fala: {densidade:.0f} "
            "caracteres por minuto. Confira se o vídeo baixado tem som."
        )
    return limpa
